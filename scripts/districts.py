import json
import sys
import osmium
from shapely.geometry import shape
from build_map import write_data

factory = osmium.geom.GeoJSONFactory()
districts = {}
for area in osmium.FileProcessor(sys.argv[1]).with_locations().with_areas(osmium.filter.TagFilter(("admin_level","9"))).with_filter(osmium.filter.EntityFilter(osmium.osm.AREA)):
    if area.orig_id() in {3390318,3390370,3390498,3391035,3391081,3391092} and not area.from_way():
        polygon = shape(json.loads(factory.create_multipolygon(area)))
        districts[area.tags["name"].split()[0]] = polygon.simplify(0.00001).__geo_interface__
assert len(districts)==6
write_data("districts.json.gz", districts)
