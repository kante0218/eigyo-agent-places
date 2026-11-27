"""places.jsonl を D1 用の SQL（places テーブル）に変換する。"""
import json, sys
def q(s):
    return "NULL" if s is None else "'" + str(s).replace("'", "''") + "'"
rows = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8")]
with open(sys.argv[2], "w", encoding="utf-8") as f:
    f.write("DELETE FROM places;\n")
    for i in range(0, len(rows), 200):
        vals = ",".join(f"({q(r['id'])},{q(r['name'])},{q(r['website'])},{q(r['domain'])},{q(r['kind'])},{q(r['pref'])},{q(r['addr'])},{r['lat']},{r['lon']})" for r in rows[i:i+200])
        f.write(f"INSERT OR REPLACE INTO places (id,name,website,domain,kind,pref,addr,lat,lon) VALUES {vals};\n")
print(len(rows), "rows")
