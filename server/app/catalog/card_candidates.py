"""Anonymous keyword probes only. See card-probe-evidence.md for provenance.

An entry in this list is not authorization to display an offer. The first
keyword request must pass the same guest, price and title checks as later rounds.
"""

ACG_CANDIDATES = (
    "502ai.vip",
    "aitaopu.com",
    "aliadafu.cc",
    "dimosky.com",
    "faka.bbanai.site",
    "fk.10886.xyz",
    "google7676.top",
    "myaistore.vip",
    "shop.rainmakerplan.com",
    "store.codesky.qzz.io",
    "svipaiai.com",
    "www.aisubmart.com",
    "www.aiyu.store",
    "xyfy.vvae.cn",
    "yufenggpt.com",
)
# Public /api/v1/public/config explicitly reported CNY for these stores.
DUJIAO_CANDIDATES = (
    "burstpro-ai.online",
    "cccrad.uk",
    "ccdawang.win",
    "kapay.shop",
    "knave.asia",
    "lemon-watermelon.com",
    "novaaishop.top",
    "nycto.store",
    "ouvg.top",
    "payforgpt.com",
    "shitaistore.com",
    "shop.aictk.shop",
    "shop.txyxt.dpdns.org",
    "shop.xujunjiong.cc",
)
# Subset of the above populations, not a second registry or a second round.
DOMESTIC_CANDIDATES: frozenset[str] = frozenset()
