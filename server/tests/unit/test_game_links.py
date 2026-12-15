from app.collectors.catalogs import cheapshark, steam


def test_cheapshark_redirect_is_one_opaque_query_value():
    url = "https://www.cheapshark.com/api/1.0/deals"
    row = {
        "steamAppID": "1145360",
        "storeID": "1",
        "salePrice": "6.99",
        "url": "/order",
    }
    offers = [row, dict(row, dealID=" "), dict(row, dealID="a+b/c%3D&next=1#x")]
    links = [q["source_url"] for _, q in cheapshark(offers, url, "1145360")]
    assert links == [
        None,
        None,
        "https://www.cheapshark.com/redirect?dealID=a%2Bb%2Fc%3D%26next%3D1%23x",
    ]
    unsafe = "https://user:pass@www.cheapshark.com/api/1.0/deals"
    assert all(
        q["source_url"] is None for _, q in cheapshark(offers, unsafe, "1145360")
    )


def test_steam_uses_only_whitelisted_app_and_store():
    data = {"price_overview": {"currency": "CNY", "final": 4600}, "url": "/order"}
    payload = {
        "1145360": {"success": True, "data": data},
        "../other": {"success": True, "data": data},
    }
    url = "https://store.steampowered.com/api/appdetails"
    [(_, offer)] = steam(payload, url)
    assert offer["source_url"] == "https://store.steampowered.com/app/1145360/"
    data["steam_appid"] = "1145361"
    assert not list(steam(payload, url))
