import sqlite3
import unittest

import bandlink_core as bl


class PublicLinkTests(unittest.TestCase):
    def test_public_hosts(self):
        self.assertEqual(bl.public_url("bnd.lc/Artist_song"), "https://bnd.lc/Artist_song")
        self.assertEqual(bl.public_url(" HTTP://ARTIST.MUZ.LC/Track-1 "), "https://artist.muz.lc/Track-1")
        self.assertEqual(bl.public_url("band.link/slug?utm_source=vk"), "https://band.link/slug?utm_source=vk")
        s = bl.public_url("artist.band.link/МойТрек")
        self.assertIn("%D0",s)
        self.assertEqual(bl.public_url(s),s)

    def test_not_shareable(self):
        for value in (bl.CABINET, "https://band.link/", "band.link/%6Danage/pages",
                      "band.link/en/login", "https://band.link.evil.example/track",
                      "https://other.example@band.link/track", "https://band.link@invalid.example/track",
                      "https://band.link:443/x", "file:///music/file", "javascript:alert(1)",
                      "band.link/test?token=secret", "https://band.link/foo#private", "band.link/../hello",
                      "band.link/a%0db", "band.link/..%2fmanage", "band.link/а\\b", "band.link/a\nb"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                bl.public_url(value)

    def test_presave_and_release(self):
        text = bl.release_post("Artist","Track","2027-02-11",True,"band.link/x")
        self.assertIn("11.02.2027",text)
        self.assertIn("Сохрани",text)
        self.assertIn("Слушай",bl.release_post("Artist","Track","",False,"band.link/x"))
        with self.assertRaises(ValueError):
            bl.release_post("a","b","",False,bl.CABINET)

    def test_codes_preserve_zeros(self):
        self.assertEqual(bl.barcode("0 36000 29145 2"), "036000291452")
        self.assertEqual(bl.barcode("4006381333931"),"4006381333931")
        self.assertEqual(bl.barcode(""),"")
        for invalid in ("036000291453","RUBB12345678","123"):
            with self.assertRaises(ValueError):
                bl.barcode(invalid)


class DataTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("PRAGMA foreign_keys=ON; CREATE TABLE track(id INTEGER PRIMARY KEY); INSERT INTO track VALUES(1),(2);")
        self.band = bl.BandLinks(self.db)
        self.raw = "Дата;Просмотры;Переходы;Пресейвы\nПн;1 000;10;2\nВт;0;0;0\nИтого;1000;10;2".encode("utf-8-sig")
        self.rows = bl.csv_rows(self.raw)

    def test_link_isolation(self):
        self.band.save(1,"band.link/test","036000291452",True,{"VK":"bnd.lc/v"})
        links = bl.BandLinks(self.db)
        self.assertEqual(links.url(1,"VK"),"https://bnd.lc/v")
        self.assertEqual(links.url(1,"Telegram"),"https://band.link/test")
        self.assertFalse(links.url(2))
        with self.assertRaises(ValueError):
            links.save(1,"band.link/test2",aliases={"VK":bl.CABINET})
        self.assertEqual(links.url(1,"VK"),"https://bnd.lc/v")
        links.save(1,"","036000291452")
        self.assertEqual(links.get(1)["upc"],"036000291452")
        self.assertFalse(links.url(1,"VK"))
        with self.assertRaises(ValueError):
            links.save(1,"",aliases={"VK":"band.link/v"})

    def test_csv_encodings(self):
        for enc in ("cp1251","utf-8-sig","utf-16"):
            for sep in (";",",","\t"):
                rows=bl.csv_rows(self.raw.decode("utf-8-sig").replace(";",sep).encode(enc))
                self.assertEqual(bl.guess_columns(rows[0]),(1,2,3))
                self.assertEqual(bl.summary(rows,(1,2,3),1,2),(1000,10,2))
                self.assertEqual(bl.summary(rows,(1,-1,3),3,3),(1000,None,2))

    def test_no_combined_totals_or_incorrect_fields(self):
        for fields,a,b in (((1,2,3),1,3),((1,1,3),1,1),((-1,-1,-1),1,1),
                           ((0,2,3),1,1),((1,2,3),2,1),((1,2,4),1,1)):
            with self.assertRaises(ValueError):
                bl.summary(self.rows,fields,a,b)
        for value in ("-1","1,23","", "1.25", "=1+2", "10%"):
            with self.assertRaises(ValueError):
                bl.summary([[value]],(0,-1,-1),0,0)

    def test_counts_only_and_duplicate_guard(self):
        args=(self.raw,self.rows,(1,2,3),1,2)
        self.band.add_report(1,"Два дня",*args)
        with self.assertRaises(ValueError):
            self.band.add_report(1,"Другое имя",*args)
        self.assertFalse(self.band.reports(2))
        self.assertEqual(self.band.archive(1)["reports"],[dict(label="Два дня",views=1000,clicks=10,presaves=2)])
        key=self.band.reports(1)[0][0]
        self.band.remove_report(2,key)
        self.assertEqual(len(self.band.reports(1)),1)
        self.band.remove_report(1,key)
        self.assertFalse(self.band.reports(1))
