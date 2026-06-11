"""Interface Streamlit — PATRIMO Chat Conformité (commit 5).

UI MINCE : elle consomme `ReponseConforme` du moteur et projette le `ModeleAffichage` (package `ui`).
ZÉRO logique métier ici (refus, vérification, mentions, confiance sont décidés par le moteur).

Garde-fous : secrets via os.environ (SEC-1, jamais st.secrets) · pas d'unsafe_allow_html sur la sortie
LLM (anti-XSS ; réservé au CSS statique) · aucun stockage des questions (transcript en session volatile,
RGPD) · disclaimer produit gravé en pied · pas d'emoji, pas d'animation (invariants V4).
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import streamlit as st

from conformite_engine import CleApiManquante, get_anthropic_key, get_generator, get_voyage_key
from conformite_engine.ingestion.embedder import get_embedder
from conformite_engine.ingestion.indexer import Indexer
from conformite_engine.ingestion.reranker import get_reranker
from conformite_engine.retrieval import Retriever
import ui
from ui import textes
from ui.tenant import ConfigTenantInvalide, charger_config_tenant

_CHROMA = str(Path(__file__).resolve().parent / "chroma")

st.set_page_config(page_title=textes.TITRE, layout="centered")

# CSS STATIQUE uniquement (contrôlé par nous) — bulles V4, alignement, monospace des références.
st.markdown(
    """
    <style>
      .main .block-container { max-width: 820px; padding-top: 2.5rem; padding-bottom: 5rem; }
      [data-testid="stChatMessage"] { margin-bottom: 1.6rem; }
      /* bulle utilisateur alignée à droite, fond Surface */
      .stChatMessage:has([data-testid="stChatMessageAvatarUser"]) {
        background: #E7ECF2; border-radius: 12px 12px 2px 12px; flex-direction: row-reverse;
      }
      /* bulle assistant : fond Brume, bord fin Bleu Patrimo */
      .stChatMessage:has([data-testid="stChatMessageAvatarAssistant"]) {
        background: #F4F6F9; border: 1px solid #023E7D; border-radius: 12px 12px 12px 2px;
      }
      /* avatars recolorés sur tokens V3 — pas d'emoji (invariant V4), on recolore les avatars par défaut */
      [data-testid="stChatMessageAvatarUser"] {
        background-color: #023E7D !important; color: #F4F6F9 !important;   /* Bleu Patrimo + glyphe Brume */
      }
      [data-testid="stChatMessageAvatarUser"] svg { fill: #F4F6F9 !important; }
      [data-testid="stChatMessageAvatarAssistant"] {
        background-color: #C5CCD8 !important; color: #001233 !important;   /* Acier + glyphe Encre */
      }
      [data-testid="stChatMessageAvatarAssistant"] svg { fill: #001233 !important; }
      code, kbd { font-size: 0.92em; }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource(show_spinner=False)
def _charger_generateur():
    """Pipeline moteur chargé UNE seule fois (embedder Voyage + Chroma + reranker + générateur)."""
    indexer = Indexer(get_embedder(), chroma_dir=_CHROMA)
    generateur = get_generator(Retriever(indexer, get_reranker()))
    return generateur, indexer.compter()


# ── Fail-fast : clés + corpus, AVANT toute saisie ──────────────────────────────
try:
    get_voyage_key()
    get_anthropic_key()
except CleApiManquante as exc:
    st.error(textes.MSG_CLE_MANQUANTE.format(detail=exc))
    st.stop()

try:
    tenant = charger_config_tenant()
except ConfigTenantInvalide as exc:
    st.error(f"Configuration cabinet invalide : {exc}")
    st.stop()

_LIEN_OFFICIEL = tenant.lien_officiel_url or textes.LIEN_OFFICIEL_URL

try:
    generateur, nb_chunks = _charger_generateur()
except Exception as exc:  # store illisible / dépendance manquante → message clair, pas de stacktrace
    st.error(f"{textes.MSG_STORE_VIDE}\n\n({exc})")
    st.stop()
if nb_chunks == 0:
    st.error(textes.MSG_STORE_VIDE)
    st.stop()


# ── En-tête ────────────────────────────────────────────────────────────────────
st.title(textes.TITRE)
st.caption(textes.BASELINE)
st.caption(f"Déployé pour {tenant.nom_cabinet}")
st.caption(textes.INDICE_STATELESS)
st.divider()

if "echanges" not in st.session_state:
    st.session_state.echanges = []  # liste de dicts {question, modele, copie}


# ── Rendu d'un échange (projection du ModeleAffichage) ──────────────────────────
def _rendre_assistant(modele: ui.ModeleAffichage, copie: str) -> None:
    with st.chat_message("assistant"):
        if modele.genre == "erreur_runtime":
            st.warning(modele.texte)
            return
        if modele.genre != "répondu":  # un des trois refus
            st.info(modele.texte)
            if modele.montre_lien_officiel:
                st.caption(textes.ORIENTATION_REFUS)
                st.link_button(textes.LIEN_OFFICIEL_LIBELLE, _LIEN_OFFICIEL)
            return
        # répondu : synthèse → sources → assise → mentions → copie
        st.markdown(modele.texte)  # sortie LLM : st.markdown SANS unsafe_allow_html (anti-XSS)
        if modele.cartes:
            st.markdown(f"**{textes.TITRE_SOURCES}**")
            for c in modele.cartes:
                with st.expander(f"{c.reference} · {c.source}"):
                    st.markdown(c.texte_integral or c.extrait)
                    if c.url:
                        st.link_button(textes.LIEN_SOURCE_LIBELLE, c.url)
        st.caption(modele.assise)
        if modele.disclaimer:
            st.caption(modele.disclaimer)
        if modele.fraicheur:
            st.caption(modele.fraicheur)
        # bloc de copie replié : le Markdown brut ne s'affiche plus en permanence ; le bouton
        # « copier » natif de st.code reste disponible une fois déplié.
        with st.expander(textes.LIBELLE_COPIE, expanded=False):
            st.code(copie, language="markdown")


def _rendre_echange(echange: dict) -> None:
    with st.chat_message("user"):
        st.markdown(echange["question"])
    _rendre_assistant(echange["modele"], echange["copie"])


# ── Suggestions (état vide) ─────────────────────────────────────────────────────
question_en_attente: str | None = None
if not st.session_state.echanges:
    st.markdown("**Pour démarrer**")
    for i, suggestion in enumerate(textes.SUGGESTIONS):
        if st.button(suggestion, key=f"sugg-{i}", use_container_width=True):
            question_en_attente = suggestion

# ── Transcript ──────────────────────────────────────────────────────────────────
for echange in st.session_state.echanges:
    _rendre_echange(echange)

# ── Saisie ──────────────────────────────────────────────────────────────────────
saisie = st.chat_input(textes.PLACEHOLDER_SAISIE)
if saisie:
    question_en_attente = saisie


# ── Traitement d'une nouvelle question ──────────────────────────────────────────
if question_en_attente:
    with st.chat_message("user"):
        st.markdown(question_en_attente)
    with st.chat_message("assistant"), st.spinner("Recherche dans le corpus réglementaire…"):
        try:
            rep = generateur.repondre(question_en_attente, k=5)
            modele = ui.modele_affichage(rep)
            copie = ui.bloc_copie_markdown(rep, date_consultation=date.today().isoformat())
        except Exception:  # incident technique : état dédié, jamais un « je ne sais pas »
            modele = ui.modele_erreur_runtime(textes.MSG_ERREUR_RUNTIME)
            copie = ""
    st.session_state.echanges.append(
        {"question": question_en_attente, "modele": modele, "copie": copie}
    )
    st.rerun()


# ── Pied de page : disclaimer PRODUIT gravé (toujours présent) ──────────────────
st.divider()
st.caption(textes.DISCLAIMER_PRODUIT)
