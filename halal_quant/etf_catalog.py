"""Public, dated documentary observations; no certification or eligibility decision."""
from copy import deepcopy

CONSULTED = "2026-12-23"
DOSSIER = "https://github.com/IbraDevWeb/halal-quant-paper/blob/main/DOSSIER_QUALIFICATION_ETF.md"
ISHARES_REPORT = "https://www.ishares.com/ch/privatkunden/de/literature/annual-report/ishares-ii-plc-annual-report-en-31-oct-26.pdf?siteEntryPassthrough=true&switchLocale=y#page=935"
ISHARES_PROSPECTUS = "https://www.ishares.com/gls-download/literature/prospectus/ishares-ii-plc-prospectus-en.pdf?siteEntryPassthrough=true&switchLocale=y"
HSBC_REPORT = "https://www.assetmanagement.hsbc.co.uk/api/v1/download/document/ie00b3s1j086/gb/en/annual%20report#page=51"
HSBC_SUPPLEMENT = "https://www.assetmanagement.hsbc.co.uk/api/v1/download/document/ie000x9fti22/gb/en/supplement"
ISHARES_EVIDENCE = {
    "opinion_id": "ISHARES_II_FY2025_20260113",
    "opinion_date": "2026-01-13", "period_end": "2025-10-31",
    "opinion_url": ISHARES_REPORT, "opinion_page": "935 (PDF)",
    "policy_url": ISHARES_PROSPECTUS, "policy_date": "2026-09-21",
    "aaoifi": "EQUIVALENCE_NOT_ESTABLISHED",
    "purification": "Politique interne annoncée à partir du 01/01/2026 ; paiements non vérifiés",
    "practice": "Exclusions de dérivés, prêt de titres et intérêt déclarées ; pratiques effectives à vérifier",
}
HSBC_EVIDENCE = {
    "opinion_id": "HSBC_ETFS_FY2025_20260422",
    "opinion_date": "2026-04-22", "period_end": "2025-12-31",
    "opinion_url": HSBC_REPORT, "opinion_page": "51 (PDF)",
    "policy_url": HSBC_SUPPLEMENT, "policy_date": "2025-12-22",
    "aaoifi": "DECLARED_BY_COMMITTEE_SCOPE_TO_VERIFY",
    "purification": "Don annuel par le fonds ; paiements non vérifiés",
    "practice": "Couverture de change et financement temporaire déclarés Shariah ; clauses à examiner",
}

FUNDS = (
    {
        "instrument_id": "ISIN:IE00B27YCN58", "name": "iShares MSCI World Islamic UCITS ETF",
        "scope": "Actions de pays développés", "fund_currency": "USD", "income": "Distribution",
        "venue": "Xetra", "mic": "XETR", "ticker": "IUSD", "listing_currency": "EUR",
        "source": "https://www.ishares.com/uk/professionals/en/products/251394/iswd",
        "document": "https://www.ishares.com/gls-download/literature/kiid/eu-priips-ishares-msci-world-islamic-ucits-etf-usd-dist-ie00b27ycn58-en.pdf",
    },
    {
        "instrument_id": "ISIN:IE00B296QM64", "name": "iShares MSCI USA Islamic UCITS ETF",
        "scope": "Actions américaines", "fund_currency": "USD", "income": "Distribution",
        "venue": "London Stock Exchange", "mic": "XLON", "ticker": "ISDU", "listing_currency": "USD",
        "source": "https://www.ishares.com/uk/individual/en/products/251393/ishares-msci-usa-islamic-ucits-etf?locale=en_GB",
        "document": "https://www.ishares.com/gls-download/literature/kiid/eu-priips-ishares-msci-usa-islamic-ucits-etf-usd-dist-ie00b296qm64-en.pdf",
    },
    {
        "instrument_id": "ISIN:IE000X9FTI22", "name": "HSBC MSCI World Islamic Screened UCITS ETF",
        "scope": "Actions de pays développés", "fund_currency": "USD", "income": "Capitalisation",
        "venue": "Euronext Paris", "mic": "XPAR", "ticker": "HIWS", "listing_currency": "EUR",
        "source": "https://www.assetmanagement.hsbc.fr/api/v1/download/document/ie000x9fti22/fr/fr/factsheet",
        "document": "https://www.assetmanagement.hsbc.fr/api/v1/download/document/ie000x9fti22/fr/fr/priips",
    },
)
EVIDENCE = {
    "ISIN:IE00B27YCN58": {**ISHARES_EVIDENCE, "kid_date": "2026-07-01",
                         "benchmark": "MSCI World Islamic Index"},
    "ISIN:IE00B296QM64": {**ISHARES_EVIDENCE, "kid_date": "2026-04-09",
                         "benchmark": "MSCI USA Islamic Index"},
    "ISIN:IE000X9FTI22": {**HSBC_EVIDENCE, "kid_date": "2026-04-07",
                         "benchmark": "MSCI World Islamic Universal Screened Select Index"},
}
REQUIRED = (
    "Actualité et périmètre de l'avis signé ; validation indépendante au référentiel du projet",
    "Rapprochement AAOIFI et MSCI ; purification effective, montant et traitement résiduel",
    "Vérification des pratiques effectives (prêt de titres, dérivés, trésorerie, financement)",
    "Droits de données, historique, calendrier et opérations sur titres de la cotation",
)
def catalog():
    """Copy the documented inventory, never an approved investment universe."""
    return {"consulted_on": CONSULTED, "mode": "PUBLIC_DOCUMENTARY_REVIEW_ONLY",
            "dossier": DOSSIER,
            "funds": [{**deepcopy(f), "certificate": "NOT_VALIDATED", "eligible": False,
                       "documentary_status": "SIGNED_OPINION_LOCATED",
                       "evidence": deepcopy(EVIDENCE[f["instrument_id"]]),
                       "required": list(REQUIRED)} for f in FUNDS]}
