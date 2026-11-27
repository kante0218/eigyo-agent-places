"""日本の OSM 抽出（Geofabrik japan-latest.osm.pbf）から、サイトを持つ事業所を取り出す。

出力: places.jsonl（1行1事業所）
使い方: python extract_places.py japan-latest.osm.pbf places.jsonl /path/to/node-index.bin
データ: © OpenStreetMap contributors, ODbL 1.0
"""
import json
import re
import sys

import osmium
import shapely.wkb
from shapely.strtree import STRtree

KEYS = ("office", "craft", "shop", "amenity", "tourism", "leisure", "healthcare", "industrial", "man_made")
SKIP_DOMAINS = re.compile(r"(facebook|instagram|twitter|x\.com|tabelog|hotpepper|line\.me|ameblo|google\.|youtube|wikipedia|jalan|rakuten|amazon|goo\.gl|bit\.ly)")
PREFS = ["北海道", "青森県", "岩手県", "宮城県", "秋田県", "山形県", "福島県", "茨城県", "栃木県", "群馬県", "埼玉県", "千葉県", "東京都", "神奈川県",
         "新潟県", "富山県", "石川県", "福井県", "山梨県", "長野県", "岐阜県", "静岡県", "愛知県", "三重県", "滋賀県", "京都府", "大阪府", "兵庫県",
         "奈良県", "和歌山県", "鳥取県", "島根県", "岡山県", "広島県", "山口県", "徳島県", "香川県", "愛媛県", "高知県", "福岡県", "佐賀県", "長崎県",
         "熊本県", "大分県", "宮崎県", "鹿児島県", "沖縄県"]
PREF_CODE = {n: "JP-%02d" % (i + 1) for i, n in enumerate(PREFS)}

wkbf = osmium.geom.WKBFactory()


def domain_of(url):
    m = re.match(r"^(?:https?://)?([^/:?#]+)", url.strip(), re.I)
    return m.group(1).lower().removeprefix("www.") if m else ""


def biz_kind(tags):
    for k in KEYS:
        v = tags.get(k)
        if v and v not in ("yes", "vacant", "no"):
            return f"{k}={v}"
    return None


class Handler(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.prefs = []   # (code, geometry)
        self.items = []

    def _save(self, oid, tags, lon, lat):
        site = tags.get("website") or tags.get("contact:website") or tags.get("url")
        if not site:
            return
        kind = biz_kind(tags)
        if not kind:
            return
        if not re.match(r"^https?://", site, re.I):
            site = "https://" + site
        d = domain_of(site)
        if not d or "." not in d or SKIP_DOMAINS.search(d):
            return
        addr = "".join(tags.get(k, "") for k in ("addr:province", "addr:city", "addr:suburb", "addr:quarter", "addr:neighbourhood", "addr:block_number"))
        self.items.append({
            "id": oid, "name": (tags.get("name") or tags.get("name:ja") or d)[:80], "website": site[:300], "domain": d,
            "kind": kind, "province": tags.get("addr:province", ""), "addr": addr[:120],
            "lat": round(lat, 5), "lon": round(lon, 5),
        })

    def node(self, n):
        if "website" in n.tags or "contact:website" in n.tags or "url" in n.tags:
            if n.location.valid():
                self._save("n%d" % n.id, n.tags, n.location.lon, n.location.lat)

    def area(self, a):
        t = a.tags
        if t.get("boundary") == "administrative" and t.get("admin_level") == "4":
            name = t.get("name") or t.get("name:ja")
            if name in PREF_CODE:
                try:
                    self.prefs.append((PREF_CODE[name], shapely.wkb.loads(wkbf.create_multipolygon(a), hex=True)))
                except Exception as e:  # noqa
                    print("pref geom error", name, e, file=sys.stderr)
            return
        if "website" in t or "contact:website" in t or "url" in t:
            try:
                g = shapely.wkb.loads(wkbf.create_multipolygon(a), hex=True)
                c = g.representative_point()
                oid = ("w%d" % a.orig_id()) if a.from_way() else ("r%d" % a.orig_id())
                self._save(oid, t, c.x, c.y)
            except Exception:
                pass


def main(src, out, idx):
    h = Handler()
    h.apply_file(src, locations=True, idx=f"sparse_file_array,{idx}")
    print("prefectures:", len(h.prefs), "places:", len(h.items), file=sys.stderr)
    geoms = [g for _, g in h.prefs]
    codes = [c for c, _ in h.prefs]
    tree = STRtree(geoms)
    seen = set()
    n = 0
    with open(out, "w", encoding="utf-8") as f:
        for it in h.items:
            key = it["domain"]
            if key in seen:
                continue
            p = shapely.Point(it["lon"], it["lat"])
            code = None
            for i in tree.query(p):
                if geoms[i].contains(p):
                    code = codes[i]
                    break
            if not code and it["province"] in PREF_CODE:
                code = PREF_CODE[it["province"]]
            if not code:
                continue
            seen.add(key)
            it["pref"] = code
            f.write(json.dumps(it, ensure_ascii=False) + "\n")
            n += 1
    print("written:", n, file=sys.stderr)


if __name__ == "__main__":
    main(*sys.argv[1:4])
