from decimal import Decimal
from unittest import mock

from django.test import SimpleTestCase

from restaurants import maps

# Real redirect targets of links shared from the Google Maps iPhone app.
SHARED_URL = (
    "https://maps.google.com/?q=Restaurante+Coque,+C.+del+Marqu%C3%A9s+del+Riscal,+11,+Chamber%C3%AD,+28010+Madrid"
    "&ftid=0xd418ca9550819a1:0x30c7803783a9b194&entry=gps&shh=CAE&g_st=iw"
)
PLACE_URL = (
    "https://www.google.com/maps/place/Casa+Lucio/@40.4122,-3.7101,17z/data=!3m1!4b1!4m6!3m5"
    "!1s0xd42262:0x1!8m2!3d40.4121831!4d-3.7088765!16s%2Fg%2F1tf"
)


class FindLinksTests(SimpleTestCase):
    def test_finds_links_in_whatsapp_text(self):
        text = (
            "[12/03/24, 21:04] Ana: tienes que ir aquí https://maps.app.goo.gl/qrCh5jV7GGF7ipTaA?g_st=iw\n"
            "[12/03/24, 21:05] Ana: y este (https://maps.app.goo.gl/dmyveMCnppidYB2h7?g_st=iw).\n"
            "repe https://maps.app.goo.gl/qrCh5jV7GGF7ipTaA?g_st=iw y otra web https://example.com"
        )
        self.assertEqual(
            maps.find_maps_links(text),
            [
                "https://maps.app.goo.gl/qrCh5jV7GGF7ipTaA?g_st=iw",
                "https://maps.app.goo.gl/dmyveMCnppidYB2h7?g_st=iw",
            ],
        )

    def test_recognises_long_and_old_style_links(self):
        self.assertTrue(maps.is_maps_link(PLACE_URL))
        self.assertTrue(maps.is_maps_link("https://goo.gl/maps/abc123"))
        self.assertTrue(maps.is_maps_link("https://maps.google.es/?q=Bar"))
        self.assertFalse(maps.is_maps_link("https://example.com/maps"))


class ParseUrlTests(SimpleTestCase):
    def test_shared_link_with_name_and_address(self):
        info = maps.parse_maps_url(SHARED_URL)
        self.assertEqual(info.name, "Restaurante Coque")
        self.assertEqual(info.address, "C. del Marqués del Riscal, 11, Chamberí, 28010 Madrid")
        self.assertIsNone(info.latitude)

    def test_place_link_prefers_pin_over_map_centre(self):
        info = maps.parse_maps_url(PLACE_URL)
        self.assertEqual(info.name, "Casa Lucio")
        self.assertEqual(info.latitude, Decimal("40.412183"))
        self.assertEqual(info.longitude, Decimal("-3.708877"))

    def test_dropped_pin(self):
        info = maps.parse_maps_url("https://maps.google.com/?q=40.4168,-3.7038")
        self.assertEqual(info.name, "")
        self.assertEqual(info.latitude, Decimal("40.416800"))

    def test_city_from_address(self):
        self.assertEqual(maps.city_from_address_text("Calle X, 1, Chamberí, 28003 Madrid"), "Madrid")
        self.assertEqual(maps.city_from_address_text("Carrer de Mallorca, 1, 08008 Barcelona"), "Barcelona")
        self.assertEqual(maps.city_from_address_text("Somewhere"), "")

    def test_expands_spanish_abbreviations(self):
        self.assertEqual(
            maps.expand_abbreviations("C. del Gral. Pardiñas, 15"), "Calle del General Pardiñas, 15"
        )
        self.assertEqual(maps.expand_abbreviations("Calle de Sta Engracia"), "Calle de Santa Engracia")
        self.assertEqual(maps.expand_abbreviations("Avda. de América"), "Avenida de América")

    def test_search_variants_go_from_precise_to_broad(self):
        variants = maps.address_search_variants(
            "Restaurante Coque", "C. del Marqués del Riscal, 11, Chamberí, 28010 Madrid"
        )
        self.assertEqual(
            variants,
            [
                "Calle del Marqués del Riscal, 11, Chamberí, 28010 Madrid",
                "Calle del Marqués del Riscal 11, 28010 Madrid",
                "Restaurante Coque, Madrid",
                "Calle del Marqués del Riscal, 28010 Madrid",
            ],
        )


class LookupTests(SimpleTestCase):
    @mock.patch.object(maps, "expand_link", return_value=SHARED_URL)
    @mock.patch.object(maps, "geocode")
    def test_falls_back_to_name_search(self, geocode, _expand):
        geocode.side_effect = [
            (None, None, ""),
            (None, None, ""),
            (Decimal("40.430686"), Decimal("-3.690514"), "Madrid"),
        ]
        info = maps.lookup_place("https://maps.app.goo.gl/WqMdmY7gTnopjkYo8?g_st=iw")
        self.assertEqual(info.name, "Restaurante Coque")
        self.assertEqual(info.city, "Madrid")
        self.assertEqual(info.latitude, Decimal("40.430686"))
        self.assertEqual(geocode.call_args_list[-1].args[0], "Restaurante Coque, Madrid")

    @mock.patch.object(maps, "expand_link", return_value=PLACE_URL)
    @mock.patch.object(maps, "reverse_geocode", return_value=("Calle Cava Baja, 35, 28005", "Madrid"))
    def test_place_link_uses_reverse_lookup(self, _reverse, _expand):
        info = maps.lookup_place("https://maps.app.goo.gl/x")
        self.assertEqual(info.address, "Calle Cava Baja, 35, 28005")
        self.assertEqual(info.city, "Madrid")

    def test_rejects_other_links(self):
        with self.assertRaises(maps.MapsLookupError):
            maps.lookup_place("https://example.com")

    def test_expand_link_follows_short_link_only(self):
        session = mock.Mock()
        session.get.return_value = mock.Mock(status_code=302, headers={"Location": SHARED_URL})
        self.assertEqual(maps.expand_link("https://maps.app.goo.gl/abc", session), SHARED_URL)
        session.get.assert_called_once()

    def test_expand_link_unwraps_consent_page(self):
        session = mock.Mock()
        consent = "https://consent.google.com/m?continue=" + "https%3A%2F%2Fwww.google.com%2Fmaps%2Fplace%2FBar"
        session.get.return_value = mock.Mock(status_code=302, headers={"Location": consent})
        self.assertEqual(maps.expand_link("https://maps.app.goo.gl/abc", session), "https://www.google.com/maps/place/Bar")

    def test_expand_link_reports_dead_link(self):
        session = mock.Mock()
        session.get.return_value = mock.Mock(status_code=404, headers={})
        with self.assertRaisesMessage(maps.MapsLookupError, "doesn't exist"):
            maps.expand_link("https://maps.app.goo.gl/abc", session)
