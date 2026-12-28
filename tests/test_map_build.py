import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts import build_map


class MapTests(TestCase):
    def test_build_small_neighborhood(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)
            source = path / "sample.osm"
            source.write_text("""<osm version="0.6">
              <node id="1" lat="51.65" lon="39.19">
                <tag k="addr:street" v="Тестовая"/><tag k="addr:housenumber" v="1"/>
                <tag k="highway" v="bus_stop"/><tag k="name" v="Остановка"/>
              </node>
              <node id="2" lat="51.652" lon="39.19"/>
              <node id="3" lat="51.652" lon="39.192"/>
              <way id="4"><nd ref="1"/><nd ref="2"/>
                <tag k="highway" v="residential"/><tag k="oneway" v="yes"/>
              </way>
              <way id="5"><nd ref="2"/><nd ref="3"/><tag k="highway" v="steps"/></way>
              <way id="6"><nd ref="1"/><nd ref="3"/><tag k="highway" v="service"/><tag k="access" v="private"/></way>
              <way id="7"><nd ref="1"/><nd ref="2"/><nd ref="3"/><nd ref="1"/>
                <tag k="leisure" v="park"/><tag k="name" v="Сквер"/>
              </way>
            </osm>""",encoding="utf-8")
            with patch.object(build_map,"DATA",path), patch("sys.argv",["build_map",str(source)]):
                build_map.main()

            def read(name):
                return json.loads(gzip.decompress((path/f"voronezh-{name}.json.gz").read_bytes()))

            self.assertEqual(read("addresses")[0][0],"Тестовая, 1")
            self.assertEqual({row[0] for row in read("amenities")},{"park","stop"})
            edges=read("graph")["edges"]
            self.assertEqual(len(edges),2)
            self.assertGreater(edges[0][3],0)
            self.assertEqual(edges[0][4],0)
            self.assertGreater(edges[1][2],0)
            self.assertEqual(edges[1][3:],[0,0])
            self.assertIn("park",[f["properties"]["style"] for f in read("map")["features"]])
