"""Offline regression checks for the Christchurch collectors."""
from unittest import TestCase, main
from unittest.mock import patch

import fetch_agency_rentals as feeds


class ListingSources(TestCase):
    def test_syndication_and_separate_units(self):
        def listing(ref, address, agency="Harcourts Christchurch"):
            return dict(id=ref, url=agency+ref, ad=address, rent=600, agency=agency, acc="Agency pin")

        rows = [listing("r123","2/45 Test Street, Ilam"),
                listing("r123","2/45 Test St, Ilam","Harcourts Gold"),
                listing("r124","3/45 Test Street, Ilam"),
                listing("r125","245 Test Street, Ilam"),
                listing("r126","Ilam"), listing("r127","Ilam")]
        result = feeds.merge_listings(rows)
        self.assertEqual(len(result),5)
        self.assertEqual(len(feeds.merge_listings(result)),5)

    def test_invalid_map_defaults_need_geocoding(self):
        row = dict(ad="45 Example Place, Ilam")
        feeds.add_pin(row,40.741895,-73.989)
        feeds.add_pin(row,-40.900557,174.885971)
        self.assertNotIn("lat",row)
        feeds.add_pin(row,"-43.51","172.58")
        self.assertEqual(row["acc"],"Agency pin")

    @patch.object(feeds.time,"sleep")
    @patch.object(feeds,"fetch")
    def test_pages_and_marker_join(self, fetch, sleep):
        def page(ref):
            return f'''<body><h2>2 properties found</h2>
                <div class="card-body"><a href="/nz/office/example/listing/{ref}-home">Home</a>
                <span class="address">1 Main Road, Ilam, NZ 8041</span>
                <span class="price">$610 / week</span></div>
                <script>var mapItemSearchResultsJSON = [{{"url":"/nz/office/partner/listing/{ref}-home",
                "lat":"-43.51","lng":"172.58"}}];</script></body>'''
        agency = dict(name="Harcourts Christchurch",base="https://example.test",path="/rent")
        fetch.side_effect=[page("r1")+'<a href="/rent?page=2">2</a>',page("r2")]
        results=feeds.scrape(agency)
        self.assertEqual([x["id"] for x in results],["r1","r2"])
        self.assertTrue(all(x["lat"]==-43.51 and x["sub"]=="Ilam" for x in results))
        fetch.side_effect=[page("r1")]
        with self.assertRaises(ValueError):
            feeds.scrape(agency)


if __name__=="__main__":
    main()
