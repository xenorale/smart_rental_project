import sys
import osmium
from build_map import in_city, write_data

rows = []


class Services(osmium.SimpleHandler):
    def collect(self, obj, kind):
        tags = obj.tags
        key = tags.get("amenity")
        if key not in {"pharmacy", "school", "kindergarten", "parking", "clinic", "hospital"}:
            return
        if key == "parking":
            if tags.get("access") in {"private", "customers", "no", "permit"}:
                return
            key = {"yes": "paid", "no": "free"}.get(tags.get("fee"), "parking")
        if kind == "node":
            lat, lon = obj.lat, obj.lon
        else:
            points = [(n.lat, n.lon) for n in obj.nodes if n.location.valid()]
            if not points:
                return
            lat, lon = [sum(v) / len(v) for v in zip(*points)]
        if in_city(lat, lon):
            rows.append([key, tags.get("name") or tags.get("ref", ""), round(lat, 6), round(lon, 6), kind, obj.id])

    def node(self, obj):
        self.collect(obj, "node")

    def way(self, obj):
        self.collect(obj, "way")


if __name__ == "__main__":
    Services().apply_file(sys.argv[1], locations=True)
    write_data("services.json.gz", rows)
