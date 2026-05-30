"""Loader du périmètre codes (CMF + Code des assurances + CGI) — résolution, cache, ingestion.

Périmètre borné (~120 articles, cap dur 130) défini section par section, parties **législative ET
réglementaire**. Résolution :
- **CMF, Code des assurances** : une arborescence `consult/legiPart` par code (en vigueur, datée) →
  filtre par blocs de numéros. Fiable et économe (1 appel/code), le `consult/code` global échouant.
- **CGI** (volumineux) : résolution **par numéro** via `/search` daté, sur une liste explicite.

Étapes : énumération → filtre vigueur (skip abrogés) → getArticle + délai poli + cache JSON brut dans
`data/raw/` → CodeChunker → Indexer. Reprenable : tout passe par le cache disque (TOC + articles).

La logique d'énumération (parsing de numéro, prédicats de bloc, marche d'arborescence) est pure et
testée hors-ligne ; les accès réseau (TOC, search, getArticle) sont validés en direct.
"""
from __future__ import annotations

import argparse
import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx

from ..models import Source
from .chunkers.code_chunker import _SEUIL_LONG, CodeChunker
from .embedder import get_embedder
from .indexer import Indexer
from .sources import (
    TEXT_ID_CGI,
    TEXT_ID_CMF,
    TEXT_ID_CODE_ASSURANCES,
    ClientPiste,
)

_RACINE = Path(__file__).resolve().parents[2]
_CACHE = _RACINE / "data" / "raw"
_CAP = 130  # plafond dur du périmètre codes
_ETAT_RETENU = "VIGUEUR"  # on n'ingère que l'en-vigueur (CHUNK-3 : pas d'abrogé/périmé)
# L533-24-1-1 n'est retenu que s'il relève de la gouvernance PRODUIT ; exclu s'il est rattaché à la
# gouvernance d'entreprise (Section 8). Vérification à la source sur fullSectionsTitre, au fetch.
_SECTION_EXCLUE_24 = "gouvernance des entreprises"
_NUM_A_VERIFIER = "L533-24-1-1"


# --- parsing de numéro (CMF / Code des assurances : préfixe L/R/D + composantes chiffrées) ---
def parser_num(num: str) -> tuple[str, tuple[int, ...]]:
    """« L533-12-4 » → ('L', (533, 12, 4)) ; « R521-1 » → ('R', (521, 1)). ('', ()) si non parsable."""
    n = (num or "").strip().replace(" ", "")
    i = 0
    while i < len(n) and n[i].isalpha():
        i += 1
    lettres, reste = n[:i], n[i:]
    composantes = tuple(int(x) for x in reste.split("-") if x.isdigit())
    return lettres, composantes


Predicat = Callable[[str, tuple[int, ...]], bool]


@dataclass(frozen=True)
class Bloc:
    label: str
    predicat: Predicat


@dataclass(frozen=True)
class CodeTOC:
    source: Source
    text_id: str
    nom: str
    blocs: tuple[Bloc, ...]


# --- périmètre (consignes de revue) ---
def _entre(c: tuple[int, ...], i: int, lo: int, hi: int) -> bool:
    return len(c) > i and lo <= c[i] <= hi


PERIMETRE_TOC: tuple[CodeTOC, ...] = (
    CodeTOC(
        "CMF",
        TEXT_ID_CMF,
        "Code monétaire et financier",
        (
            Bloc("CIF L.541-x", lambda l, c: l == "L" and c[:1] == (541,)),
            Bloc("CIF R/D.541-x", lambda l, c: l in ("R", "D") and c[:1] == (541,)),
            Bloc("PSI L.533-11→22-4", lambda l, c: l == "L" and c[:1] == (533,) and _entre(c, 1, 11, 22)),
            Bloc("PSI D.533-x", lambda l, c: l == "D" and c[:1] == (533,)),
            # gouvernance produit : L.533-24, -24-1, -24-1-1 ; on EXCLUT -24-2/-24-3 (Section 8,
            # gouvernance d'entreprise, hors périmètre). Rattachement de -24-1-1 vérifié à la source
            # (fullSectionsTitre) au fetch, et écarté aussi s'il relève de la gouvernance d'entreprise.
            Bloc("L.533-24 gouv. produit", lambda l, c: l == "L" and c[:2] == (533, 24) and (len(c) < 3 or c[2] == 1)),
            Bloc("L.321-1/2", lambda l, c: l == "L" and c[:1] == (321,) and _entre(c, 1, 1, 2)),
        ),
    ),
    CodeTOC(
        "Code assurances",
        TEXT_ID_CODE_ASSURANCES,
        "Code des assurances",
        (
            # L.521-1 à L.522-7 (521 en entier ; 522 borné à 7) — L.512-x (ORIAS) exclu de fait
            Bloc("L.521-1→522-7", lambda l, c: l == "L" and (c[:1] == (521,) or (c[:1] == (522,) and _entre(c, 1, 1, 7)))),
            Bloc("R.521/522-x", lambda l, c: l == "R" and c[:1] in ((521,), (522,))),
            Bloc("L.511-1", lambda l, c: l == "L" and c[:2] == (511, 1)),
            Bloc("L.516-1/2", lambda l, c: l == "L" and c[:1] == (516,) and _entre(c, 1, 1, 2)),
        ),
    ),
)

# CGI : numérotation sans préfixe, résolue par numéro (liste explicite de la revue)
CGI_SOURCE: Source = "CGI"
CGI_NOM = "Code général des impôts"
PERIMETRE_CGI: tuple[str, ...] = (
    "125-0 A", "990 I", "757 B", "200 A", "125 A", "117 quater", "150-0 A", "150-0 B",
    "150-0 B ter", "150-0 D", "157", "163 quatervicies", "777", "779", "790 G", "787 B",
    "787 C", "793", "669", "964", "965", "975", "977", "978", "199 terdecies-0 A",
)


# --- marche d'arborescence legiPart (pur) ---
def articles_du_toc(toc: dict) -> list[dict]:
    """Aplatit l'arborescence legiPart en liste d'articles {num, etat, id, chemin}."""
    out: list[dict] = []

    def walk(section: dict, chemin: str) -> None:
        p = f"{chemin} > {section.get('title') or ''}".strip(" >")
        for a in section.get("articles") or []:
            out.append({"num": a.get("num"), "etat": a.get("etat"), "id": a.get("id"), "chemin": p})
        for s in section.get("sections") or []:
            walk(s, p)

    for s in toc.get("sections") or []:
        walk(s, "")
    return out


def selectionner(articles: list[dict], blocs: tuple[Bloc, ...]) -> dict[str, list[dict]]:
    """Range les articles en vigueur par bloc (1er bloc qui matche). Articles hors blocs ignorés."""
    par_bloc: dict[str, list[dict]] = {b.label: [] for b in blocs}
    for a in articles:
        if a.get("etat") != _ETAT_RETENU or not a.get("num"):
            continue
        lettres, comp = parser_num(a["num"])
        for b in blocs:
            if b.predicat(lettres, comp):
                par_bloc[b.label].append(a)
                break
    return par_bloc


# --- accès réseau + cache (reprenable) ---
def _charger_toc(client: ClientPiste, text_id: str, cache_dir: Path) -> dict:
    cache = cache_dir / f"toc_{text_id}.json"
    if cache.exists():
        return json.loads(cache.read_text("utf-8"))
    toc = client.consult_legipart(text_id)
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(toc, ensure_ascii=False), encoding="utf-8")
    return toc


def enumerer(client: ClientPiste, cache_dir: Path = _CACHE, delai: float = 1.0) -> dict:
    """Résout tout le périmètre SANS récupérer le contenu (pas de getArticle). Renvoie un rapport."""
    rapport: dict = {"toc": {}, "cgi": {}, "total": 0}
    vus: set[str] = set()

    for code in PERIMETRE_TOC:
        toc = _charger_toc(client, code.text_id, cache_dir)
        articles = articles_du_toc(toc)
        par_bloc = selectionner(articles, code.blocs)
        blocs_rapport = {}
        for label, arts in par_bloc.items():
            ids = [a["id"] for a in arts if a["id"] and a["id"] not in vus]
            vus.update(ids)
            blocs_rapport[label] = {"n": len(arts), "nums": [a["num"] for a in arts]}
            rapport["total"] += len(arts)
        rapport["toc"][code.nom] = blocs_rapport

    for num in PERIMETRE_CGI:
        time.sleep(delai)
        aid = client.rechercher_article_id(CGI_NOM, num)
        rapport["cgi"][num] = aid
        if aid:
            rapport["total"] += 1
    return rapport


def afficher_dry_run(rapport: dict) -> None:
    print("=== Énumération du périmètre codes (dry-run, aucun contenu récupéré) ===\n")
    for nom, blocs in rapport["toc"].items():
        print(nom)
        for label, info in blocs.items():
            print(f"  {label:22} {info['n']:3}  {info['nums'][:12]}")
    manquants = [n for n, aid in rapport["cgi"].items() if not aid]
    print(f"\nCGI (résolus par numéro) : {sum(1 for v in rapport['cgi'].values() if v)}/{len(rapport['cgi'])}")
    if manquants:
        print(f"  ⚠ non résolus : {manquants}")
    print(f"\nTOTAL périmètre : {rapport['total']}  (cap {_CAP})", "✅" if rapport["total"] <= _CAP else "❌ DÉPASSE LE CAP")


def resoudre_cibles(client: ClientPiste, cache_dir: Path = _CACHE, delai: float = 1.0) -> list[dict]:
    """Liste des articles cibles {source, num, id, bloc} — TOC pour CMF/assurances, /search pour CGI.

    Mise en cache dans data/raw/cibles.json (la résolution CGI par /search refait sinon 25 appels).
    """
    cache = cache_dir / "cibles.json"
    if cache.exists():
        return json.loads(cache.read_text("utf-8"))
    cibles: list[dict] = []
    vus: set[str] = set()
    for code in PERIMETRE_TOC:
        par_bloc = selectionner(articles_du_toc(_charger_toc(client, code.text_id, cache_dir)), code.blocs)
        for label, arts in par_bloc.items():
            for a in arts:
                if a["id"] and a["id"] not in vus:
                    vus.add(a["id"])
                    cibles.append({"source": code.source, "num": a["num"], "id": a["id"], "bloc": f"{code.nom} · {label}"})
    for num in PERIMETRE_CGI:
        time.sleep(delai)
        aid = client.rechercher_article_id(CGI_NOM, num)
        if aid and aid not in vus:
            vus.add(aid)
            cibles.append({"source": CGI_SOURCE, "num": num, "id": aid, "bloc": "Code général des impôts"})
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(cibles, ensure_ascii=False, indent=2), encoding="utf-8")
    return cibles


def _charger_article(client: ClientPiste, art_id: str, cache_dir: Path, delai: float) -> dict:
    """getArticle avec cache JSON brut (data/raw/articles/) — reprenable. Backoff sur 429."""
    cache = cache_dir / "articles" / f"{art_id}.json"
    if cache.exists():
        return json.loads(cache.read_text("utf-8"))["article"]
    for essai in range(4):
        try:
            rep = client.get_article(art_id)
            break
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 429 and essai < 3:
                time.sleep(6 * (essai + 1))
                continue
            raise
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(rep, ensure_ascii=False), encoding="utf-8")
    time.sleep(delai)  # délai poli, uniquement après un vrai appel réseau
    return rep["article"]


def fetch_et_chunk(client: ClientPiste, cache_dir: Path = _CACHE, delai: float = 0.8) -> dict:
    """Récupère + cache + chunke tout le périmètre (PAS d'embedding). Renvoie un rapport d'échantillon."""
    cibles = resoudre_cibles(client, cache_dir)
    par_bloc: dict[str, dict] = {}
    anomalies: list[str] = []
    exclus: list[str] = []
    total_chunks = 0
    for c in cibles:
        art = _charger_article(client, c["id"], cache_dir, delai)
        if c["num"] == _NUM_A_VERIFIER:  # vérification à la source (gouvernance produit vs entreprise)
            fst = art.get("fullSectionsTitre", "")
            print(f"  ↳ {_NUM_A_VERIFIER} rattaché à : {fst!r}")
            if _SECTION_EXCLUE_24 in fst.lower():
                exclus.append(f"{c['num']} (gouvernance d'entreprise — exclu à la source)")
                continue
        res = CodeChunker(c["source"]).decouper(art)
        b = par_bloc.setdefault(c["bloc"], {"articles": 0, "chunks": 0, "refs": []})
        b["articles"] += 1
        b["chunks"] += len(res.chunks)
        total_chunks += len(res.chunks)
        if len(b["refs"]) < 3 and res.chunks:
            b["refs"].append(res.chunks[0].reference if len(res.chunks) == 1 else f"{res.chunks[0].reference} … (+{len(res.chunks)-1})")
        n_car = len(art.get("texte", ""))
        if not res.chunks:
            anomalies.append(f"{c['num']} → 0 chunk (vérifier)")
        elif n_car > _SEUIL_LONG and len(res.chunks) == 1:
            anomalies.append(f"{c['num']} → long ({n_car}c) mais NON découpé")
    return {"par_bloc": par_bloc, "anomalies": anomalies, "exclus": exclus,
            "articles": sum(b["articles"] for b in par_bloc.values()), "chunks": total_chunks}


def afficher_fetch(rapport: dict) -> None:
    print("\n=== Fetch + chunk du périmètre (aucun embedding) ===\n")
    for bloc, info in rapport["par_bloc"].items():
        print(f"  {bloc:46} {info['articles']:3} art → {info['chunks']:4} chunks   ex: {info['refs']}")
    if rapport["exclus"]:
        print("\nExclus à la source :", rapport["exclus"])
    if rapport["anomalies"]:
        print("\n⚠ Anomalies de découpe :")
        for a in rapport["anomalies"]:
            print("   -", a)
    else:
        print("\n✅ Aucune anomalie de découpe (aucun article long laissé d'un seul tenant).")
    print(f"\nTOTAL : {rapport['articles']} articles → {rapport['chunks']} chunks (non indexés)")


def chunks_codes(client: ClientPiste, cache_dir: Path = _CACHE, delai: float = 0.3) -> tuple:
    """(chunks, parents) pour tout le périmètre, depuis le cache (vérif source 24-1-1 incluse)."""
    chunks: list = []
    parents: dict = {}
    for c in resoudre_cibles(client, cache_dir, delai):
        art = _charger_article(client, c["id"], cache_dir, delai)
        if c["num"] == _NUM_A_VERIFIER and _SECTION_EXCLUE_24 in (art.get("fullSectionsTitre", "")).lower():
            continue  # gouvernance d'entreprise → exclu (vérifié à la source)
        res = CodeChunker(c["source"]).decouper(art)
        chunks += list(res.chunks)
        parents.update(res.parents)
    return tuple(chunks), parents


def indexer_perimetre(client: ClientPiste, cache_dir: Path = _CACHE, chroma_dir: str | None = None):
    """Embedde (Voyage, pleine vitesse) + indexe le périmètre codes dans Chroma. Renvoie (indexer, n)."""
    chunks, parents = chunks_codes(client, cache_dir)
    idx = Indexer(get_embedder(), chroma_dir=chroma_dir or str(_RACINE / "chroma"))
    n = idx.indexer(chunks, parents)
    return idx, n


# questions de contrôle (fiscal + conduite) pour le retrieval de validation post-indexation
QUESTIONS_INDEX = (
    "Quelle est la fiscalité d'un rachat sur un contrat d'assurance-vie de plus de huit ans ?",
    "À quelles conditions s'applique l'exonération Dutreil sur la transmission de titres de société ?",
    "Quels actifs entrent dans l'assiette de l'impôt sur la fortune immobilière ?",
    "Quelles obligations d'information un conseiller en investissements financiers doit-il respecter ?",
    "Un prestataire de services d'investissement peut-il percevoir des rétrocessions de commissions ?",
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Loader périmètre codes (PISTE).")
    parser.add_argument("--fetch", action="store_true", help="récupère + chunke (pas d'embedding)")
    parser.add_argument("--index", action="store_true", help="embedde + indexe dans Chroma + retrieval de contrôle")
    args = parser.parse_args()
    client = ClientPiste()
    try:
        if args.index:
            idx, n = indexer_perimetre(client)
            print(f"Indexé : {n} chunks codes → Chroma ({idx.compter()} dans la collection).\n")
            for q in QUESTIONS_INDEX:
                print("=" * 100)
                print("Q:", q)
                for h in idx.rechercher(q, n=4):
                    print(f"  [{h['distance']:.3f}] {h['source']:16} {h['reference']:34} {h['extrait'][:70]!r}")
            print("=" * 100)
        elif args.fetch:
            afficher_fetch(fetch_et_chunk(client))
        else:
            afficher_dry_run(enumerer(client))
    finally:
        client.fermer()


if __name__ == "__main__":
    main()
