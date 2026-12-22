"""Public issuer identification only. No prices, certification, or eligibility."""
from copy import deepcopy

CONSULTED = "2026-12-22"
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
        "document": "https://www.blackrock.com/uk/literature/kiid/ucits_kiid-ishares-msci-usa-islamic-ucits-etf-usd-dist-gb-ie00b296qm64-en.pdf",
    },
    {
        "instrument_id": "ISIN:IE000X9FTI22", "name": "HSBC MSCI World Islamic Screened UCITS ETF",
        "scope": "Actions de pays développés", "fund_currency": "USD", "income": "Capitalisation",
        "venue": "Euronext Paris", "mic": "XPAR", "ticker": "HIWS", "listing_currency": "EUR",
        "source": "https://www.assetmanagement.hsbc.fr/api/v1/download/document/ie000x9fti22/fr/fr/factsheet",
        "document": "https://live.euronext.com/en/product/etfs/IE000X9FTI22-XPAR",
    },
)
REQUIRED = (
    "Certificat / rapport du comité Shariah applicable et daté",
    "Méthodologie, purification et distributions",
    "Vérification des pratiques du fonds (prêt de titres, dérivés, trésorerie)",
    "Droits de données, historique, calendrier et opérations sur titres de la cotation",
)
def catalog():
    """Copy the documented inventory, never an approved investment universe."""
    return {"consulted_on": CONSULTED, "mode": "PUBLIC_IDENTIFICATION_ONLY",
            "funds": [{**deepcopy(f), "certificate": "NOT_VALIDATED", "eligible": False,
                       "required": list(REQUIRED)} for f in FUNDS]}
