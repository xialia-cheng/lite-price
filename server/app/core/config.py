import re
from ipaddress import ip_address
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def public_review_ip(host: str) -> bool:
    addr = ip_address(host)
    return (
        addr.is_global
        and not addr.is_multicast
        and not addr.is_reserved
        and not addr.is_unspecified
        and not getattr(addr, "ipv4_mapped", None)
        and not getattr(addr, "sixtofour", None)
    )


def valid_review_base(base: str) -> bool:
    """No network at config/API startup. The worker pins a public IP per request."""
    if (
        not base.startswith("https://")
        or not base.isascii()
        or any(c.isspace() or not c.isprintable() or c in "?#%@\\" for c in base)
    ):
        return False
    try:
        url = urlsplit(base)
        host = url.hostname
        if (
            not host
            or len(host) > 253
            or url.port == 0
            or url.netloc.endswith(":")
            or not re.fullmatch(r"(?:/[\w.~-]+)*/?", url.path)
            or any(part in (".", "..") for part in url.path.split("/"))
        ):
            return False
    except ValueError:
        return False
    try:
        return public_review_ip(host)
    except ValueError:
        return bool(
            re.fullmatch(
                r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", host
            )
            and not host.endswith(
                (
                    ".localhost",
                    ".local",
                    ".internal",
                    ".lan",
                    ".home",
                    ".arpa",
                    ".onion",
                )
            )
        )


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", hide_input_in_errors=True
    )
    database_url: str = "sqlite:///liteprice.db"
    jwt_secret: SecretStr
    jwt_expire_days: int = 30
    environment: Literal["development", "production"] = "development"
    mail_provider: Literal["resend", "smtp", "console"] = "console"
    mail_from: str = ""
    mail_api_key: SecretStr = SecretStr("")
    smtp_host: str = ""
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")
    admin_email: str = ""
    collector_enabled: bool = False
    official_midjourney_enabled: bool = False
    official_perplexity_enabled: bool = False
    ai_review_enabled: bool = False
    ai_shadow_enabled: bool = False
    enable_tier1_whitelist: bool = False
    ai_api_base: str = Field(default="", repr=False)
    ai_api_key: SecretStr = Field(default=SecretStr(""), repr=False)
    ai_model: str = ""
    ai_review_batch_size: int = 20
    ai_review_timeout_s: float = 15.0
    aiprice_lowest_url: str = "https://raw.githubusercontent.com/AIprice-club/aiprice/main/data/kawang-lowest.json"
    aiprice_official_url: str = "https://raw.githubusercontent.com/AIprice-club/aiprice/main/data/official-price.json"
    new_api_base: str = ""
    sub2api_pricing_url: str = ""
    # Bare host names. Explicit blank disables a list, not the legacy single URL.
    new_api_bases: str = (
        "9527code.com,www.umapis.com,newapi.dragon3api.com,www.hejuapi.com,"
        "api.kksj.org,fast.smartaipro.cn,8yes.cc,4router.net,www.180txt.cn,"
        "api.aifoxspa.com,aiberm.com,aimoniker.top,api.aipaibox.com,"
        "api.bianxieai.com,api.dxlingxiapi.top,api.ekan8.com,api.gemai.cc,"
        "api.ikuncode.cc,api.nekoapi.com,apirouter.ai,blankapi.com,buzzai.cc,"
        "doro.lol,fushengyunsuan.cn,go.sbgpt.site,gpt-agent.cc,kiosapi.com,meow61.my,"
        "new.yunai.link,newapi.youkies.space,nowcoding.ai,onetoken.one,poloai.top,"
        "qianxing.pro,seedance.nz,sparkcode.top,switchbase.vip,unifiedapi.cloud,"
        "www.duckcoding.ai,www.ggwk1.online,xeduapi.com,zerocode.sbs"
    )
    sub2api_bases: str = (
        "mfttai.com,wawazz.xyz,apinode.ltd,sub.callai.one,codex666ai.com,"
        "790053500.com,api.rtoc.cc,xingyi888.com"
    )
    zivv_url: str = "https://zivv.pro/api/models/hub"
    onehop_url: str = "https://api.onehop.ai/public/models"
    frankfurter_url: str = "https://api.frankfurter.dev/v1/latest"
    openrouter_url: str = "https://openrouter.ai/api/v1/models"
    sinan_url: str = "https://compute.sinanlab.com/data_v2.json"
    mofcloud_url: str = (
        "https://raw.githubusercontent.com/mofcloud/cloud-pricing"
        "/main/data/gpu-instances.csv"
    )
    united_compute_url: str = (
        "https://raw.githubusercontent.com/United-Compute/gpu-price-tracker"
        "/main/data/offers.json"
    )
    genai_prices_url: str = (
        "https://raw.githubusercontent.com/pydantic/genai-prices"
        "/main/prices/new_data/v2/data_slim.json"
    )
    aiapiprice_url: str = "https://aiapiprice.com/llms.txt"
    aiapiprice_subscriptions_url: str = "https://aiapiprice.com/subscriptions.md"
    real_api_pricing_url: str = (
        "https://raw.githubusercontent.com/Fei-Craft/real-api-pricing"
        "/main/derived/points.csv"
    )
    xianbao_url: str = "https://new.xianbao.fun/api/v1/meta"
    v2ex_free_url: str = "https://www.v2ex.com/feed/free.xml"
    v2ex_deals_url: str = "https://www.v2ex.com/feed/deals.xml"
    v2ex_share_url: str = "https://www.v2ex.com/feed/share.xml"
    sspai_url: str = "https://sspai.com/feed"
    appinn_url: str = "https://www.appinn.com/feed/"
    iplaysoft_url: str = "https://feed.iplaysoft.com/"
    ghxi_url: str = "https://www.ghxi.com/feed"
    ithome_url: str = "https://www.ithome.com/rss/"
    ifanr_url: str = "https://www.ifanr.com/feed"
    xianbaoju_url: str = "https://www.xianbaoju.com/rss.xml"
    kejimiaozai_url: str = "https://www.kejimiaozai.com/feed/"
    steam_url: str = "https://store.steampowered.com/api/appdetails"
    cheapshark_url: str = "https://www.cheapshark.com/api/1.0/deals"
    gog_url: str = "https://api.gog.com/products/prices"
    shadeform_url: str = "https://api.shadeform.ai/v1/instances/types"
    vast_ai_url: str = "https://console.vast.ai/api/v0/bundles/"
    dnsimple_url: str = "https://dnsimple.com/tlds"
    namecom_url: str = "https://www.name.com/pricing"
    vultr_url: str = "https://api.vultr.com/v2/plans"
    linode_url: str = "https://api.linode.com/v4/linode/types"
    aws_lightsail_url: str = "https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonLightsail/current/us-east-1/index.json"
    ovh_vps_url: str = "https://api.us.ovhcloud.com/1.0/order/catalog/public/vps"
    otter_url: str = "https://shuita.xyz/llms.txt"
    otter_github_url: str = ""
    tokenprice_url: str = "https://tokenprice.cc/md/relay/gpt.md"
    porkbun_url: str = "https://api.porkbun.com/api/json/v3/pricing/get"
    kbb_xmang_url: str = "https://xmang.cc/inside/getGoods"
    kkam_url: str = "https://vip.kkam.cn/inside/getGoods"
    kbb_dong_url: str = "https://dong.im01.cn/inside/getGoods"
    cccsup_url: str = "https://vip.cccsup.com/front/goods/goods_list"
    dayu_url: str = "https://vip.dayu22.cn/front/goods/goods_list"
    wyhao68_url: str = "https://vip.wyhao68.cn/front/goods/goods_list"
    yike_url: str = "https://shop.yikequanyi.com/front/goods/goods_list"
    cccsup_sign_key: SecretStr = SecretStr("")
    dayu_sign_key: SecretStr = SecretStr("")
    wyhao68_sign_key: SecretStr = SecretStr("")
    yike_sign_key: SecretStr = SecretStr("")
    qy91_url: str = ""
    qy91_sign_key: SecretStr = SecretStr("")
    xmfaka_url: str = ""
    xmfaka_sign_key: SecretStr = SecretStr("")
    yichuang_url: str = ""
    yichuang_sign_key: SecretStr = SecretStr("")
    qcqcq_url: str = ""
    qcqcq_sign_key: SecretStr = SecretStr("")
    dbcard_url: str = ""
    dbcard_sign_key: SecretStr = SecretStr("")
    ssmvip_url: str = ""
    ssmvip_sign_key: SecretStr = SecretStr("")
    lcsup_url: str = ""
    lcsup_sign_key: SecretStr = SecretStr("")
    tianysup_url: str = ""
    tianysup_sign_key: SecretStr = SecretStr("")
    gouyin_url: str = ""
    gouyin_sign_key: SecretStr = SecretStr("")
    abc101_url: str = ""
    abc101_sign_key: SecretStr = SecretStr("")
    suixin_url: str = ""
    suixin_sign_key: SecretStr = SecretStr("")
    wanyu_url: str = ""
    wanyu_sign_key: SecretStr = SecretStr("")
    kami10_url: str = ""
    kami10_sign_key: SecretStr = SecretStr("")
    vxes_url: str = ""
    vxes_sign_key: SecretStr = SecretStr("")
    dujiao_next_url: str = ""
    dujiao_next_currency: str = ""
    acg_faka_url: str = ""
    acg_faka_currency: str = ""
    # Parsed per host in the registry: one bad route must not crash startup.
    card_html_searches: str = "{}"
    collector_params: dict[str, dict[str, str]] = Field(default_factory=dict)
    backup_target: str = ""
    backup_passphrase: SecretStr = SecretStr("")
    log_level: str = "INFO"

    @field_validator(
        "ai_review_enabled",
        "ai_shadow_enabled",
        "enable_tier1_whitelist",
        "ai_review_batch_size",
        "ai_review_timeout_s",
        mode="wrap",
    )
    @classmethod
    def parse_optional_review(cls, value, handler, info):
        # Optional classifier mistakes must not take down the API or worker.
        try:
            return handler(value)
        except ValidationError:
            return (
                0
                if info.field_name in {"ai_review_batch_size", "ai_review_timeout_s"}
                else False
            )

    def shadow_configured(self) -> bool:
        # Existing reviewer keys do not authorize a new external data scope.
        return self.ai_shadow_enabled and self.review_configured()

    def review_configured(self) -> bool:
        key = self.ai_api_key.get_secret_value()
        return (
            self.ai_review_enabled
            and 1 <= self.ai_review_batch_size <= 100
            and 0 < self.ai_review_timeout_s <= 120
            and bool(self.ai_model.strip())
            and bool(key.strip())
            and key.isascii()
            and key.isprintable()
            and valid_review_base(self.ai_api_base)
        )

    @model_validator(mode="after")
    def validate_config(self):
        if len(self.jwt_secret.get_secret_value().encode()) < 32:
            raise ValueError("JWT_SECRET requires 32 random bytes or more")
        if self.environment == "production" and (
            self.mail_provider == "console"
            or not self.admin_email
            or not self.backup_passphrase
        ):
            raise ValueError("Production requires mail, admin and backup credentials")
        if self.mail_provider != "console" and not self.mail_from:
            raise ValueError("Missing MAIL_FROM")
        if self.mail_provider == "smtp" and not (
            self.smtp_host and self.smtp_user and self.smtp_password
        ):
            raise ValueError("Missing SMTP settings")
        if self.mail_provider == "resend" and not self.mail_api_key:
            raise ValueError("Missing MAIL_API_KEY")
        if not self.review_configured():
            self.ai_review_enabled = False
        return self


settings = Settings()
