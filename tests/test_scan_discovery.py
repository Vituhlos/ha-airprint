import unittest
from airprint.scanner.discovery import advertisement
from airprint.scanner.escl import Profile

ID = "9c1027e4-7f1f-42db-8857-2e55419ecf05"


class DiscoveryTests(unittest.TestCase):
    def test_txt_matches_profile(self):
        profile = Profile(formats=("image/jpeg","image/png","application/pdf"))
        args = advertisement("PBAS Virtual Scanner",12345,ID,profile)
        self.assertEqual(args[2:5],["PBAS Virtual Scanner","_uscan._tcp","12345"])
        txt = dict(item.split("=",1) for item in args[5:])
        self.assertEqual(txt["rs"],"eSCL")
        self.assertEqual(txt["pdl"],",".join(profile.formats))
        self.assertEqual(txt["UUID"],ID)
        self.assertEqual(txt["is"],"platen")
        self.assertEqual(txt["cs"],"color")
        self.assertEqual(txt["duplex"],"F")

    def test_invalid_values(self):
        for name,port,uid in (("-bad",631,ID),("x\n",631,ID),("x"*64,631,ID),
                              ("ok",0,ID),("ok",True,ID),("ok",631,"bad")):
            with self.assertRaises(ValueError):
                advertisement(name,port,uid,Profile())
        with self.assertRaises(ValueError):
            advertisement("ok",631,ID,Profile(formats=("unknown",)))


if __name__=="__main__":
    unittest.main(verbosity=2)
