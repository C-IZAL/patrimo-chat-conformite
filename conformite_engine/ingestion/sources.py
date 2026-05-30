"""Accès aux sources officielles pour seeder le mini-corpus (fetch fin, pas le loader batch).

- **EUR-Lex** (DDA, CELEX) : public, sans auth — validé.
- **AMF** (doctrine) : pas d'API ; téléchargement de PDF par URL (plan de classement) — validé.
- **PISTE / API Légifrance** (codes CMF + Code des assurances) : OAuth2 client_credentials, PROD
  (`api.piste.gouv.fr`, sandbox non testée). Le client + `getArticle` suivent la doc Légifrance ;
  ils restent à valider EN DIRECT à la première requête (risque #2 du cadrage). Le loader batch
  complet (résolution numéro → LEGIARTI via `consult/code`, pagination, filtre vigueur à l'échelle)
  est l'étape suivante.

Secrets via os.environ (SEC-1).
"""
from __future__ import annotations

import time
from pathlib import Path

import httpx

from ..config import (
    get_piste_base_url,
    get_piste_client_id,
    get_piste_client_secret,
    get_piste_oauth_url,
)

_UA = {"User-Agent": "patrimo-chat-conformite/0.1 (ingestion mini-corpus)"}
_LEGI_APP = "/dila/legifrance/lf-engine-app"

# textId Légifrance des codes du périmètre
TEXT_ID_CMF = "LEGITEXT000006072026"              # Code monétaire et financier
TEXT_ID_CODE_ASSURANCES = "LEGITEXT000006073984"  # Code des assurances

CELEX_DDA = "32016L0097"


class ClientPiste:
    """Client OAuth2 client_credentials pour l'API Légifrance via PISTE.

    Le token expire ~1h ; il est rafraîchi automatiquement. À valider en direct (creds requis).
    """

    def __init__(self) -> None:
        self._client_id = get_piste_client_id()
        self._client_secret = get_piste_client_secret()
        self._base = get_piste_base_url().rstrip("/")
        self._oauth = get_piste_oauth_url()
        self._token: str | None = None
        self._expire_a: float = 0.0
        self._http = httpx.Client(timeout=30, headers=_UA)

    def _assurer_token(self) -> str:
        if self._token and time.time() < self._expire_a - 60:
            return self._token
        r = self._http.post(
            self._oauth,
            data={
                "grant_type": "client_credentials",
                "client_id": self._client_id,
                "client_secret": self._client_secret,
                "scope": "openid",
            },
        )
        r.raise_for_status()
        data = r.json()
        self._token = data["access_token"]
        self._expire_a = time.time() + float(data.get("expires_in", 3600))
        return self._token

    def _post(self, chemin: str, charge: dict) -> dict:
        token = self._assurer_token()
        r = self._http.post(
            f"{self._base}{_LEGI_APP}{chemin}",
            json=charge,
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
        )
        r.raise_for_status()
        return r.json()

    def get_article(self, legiarti_id: str) -> dict:
        """Article par identifiant LEGIARTI (POST /consult/getArticle)."""
        return self._post("/consult/getArticle", {"id": legiarti_id})

    def rechercher_article_id(self, code_nom: str, num: str) -> str | None:
        """Résout un numéro d'article dans un code → identifiant LEGIARTI (POST /search).

        `code_nom` = libellé exact du code (facette NOM_CODE), p. ex. « Code monétaire et financier ».
        `num` = numéro sans espaces ni point, p. ex. « L533-12 ». Renvoie le 1er article en vigueur,
        ou None. La table des matières (`consult/code`) étant indisponible côté sandbox, c'est la
        voie de résolution num → LEGIARTI retenue pour seeder le mini-corpus.
        """
        payload = {
            "recherche": {
                "champs": [
                    {
                        "typeChamp": "NUM_ARTICLE",
                        "criteres": [
                            {"typeRecherche": "EXACTE", "valeur": num, "operateur": "ET"}
                        ],
                        "operateur": "ET",
                    }
                ],
                "filtres": [{"facette": "NOM_CODE", "valeurs": [code_nom]}],
                "pageNumber": 1,
                "pageSize": 5,
                "operateur": "ET",
                "sort": "PERTINENCE",
                "typePagination": "ARTICLE",
            },
            "fond": "CODE_DATE",
        }
        res = self._post("/search", payload)
        for resultat in res.get("results", []):
            for section in resultat.get("sections", []):
                for extrait in section.get("extracts", []):
                    if extrait.get("id"):
                        return extrait["id"]
        return None

    def consult_code(self, text_id: str, date_ms: int | None = None) -> dict:
        """Table des matières d'un code (POST /consult/code) — résout numéro d'article → LEGIARTI."""
        charge: dict = {"textId": text_id}
        if date_ms is not None:
            charge["date"] = date_ms
        return self._post("/consult/code", charge)

    def fermer(self) -> None:
        self._http.close()


def fetch_eurlex(celex: str = CELEX_DDA) -> bytes:
    """Récupère le HTML d'un texte EUR-Lex par CELEX (version de base). Public, sans auth."""
    url = f"https://eur-lex.europa.eu/legal-content/FR/TXT/HTML/?uri=CELEX:{celex}"
    r = httpx.get(url, timeout=60, follow_redirects=True, headers=_UA)
    r.raise_for_status()
    return r.content


def telecharger(url: str, destination: str | Path) -> Path:
    """Télécharge un fichier (ex. PDF de doctrine AMF) vers `destination`."""
    r = httpx.get(url, timeout=120, follow_redirects=True, headers=_UA)
    r.raise_for_status()
    dest = Path(destination)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(r.content)
    return dest
