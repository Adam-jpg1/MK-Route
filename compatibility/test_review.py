from review import CHECKS,DETECTION,validate,STAGES,CATALOG
import unittest

class Gates(unittest.TestCase):
    def test_register(self):
        from pathlib import Path
        register=(Path(__file__).resolve().parents[1]/"GAMES.md").read_text()
        expected={"Fortnite","Valorant","Counter-Strike 2","Apex Legends","Rocket League",
                  "Call of Duty","Overwatch 2","League of Legends","Rainbow Six Siege",
                  "PUBG","Marvel Rivals","Roblox","Minecraft","Escape from Tarkov","Battlefield","GTA Online"}
        self.assertEqual(set(CATALOG),expected)
        for title,policy in CATALOG.items():
            with self.subTest(title=title):
                self.assertIs(type(policy["hold"]),bool)
                self.assertTrue(policy["review"].strip())
                self.assertTrue(policy["source"].startswith("https://"))
                rows=[s for s in register.splitlines() if s.startswith(f"| {title} |")]
                self.assertEqual(len(rows),1)
                self.assertIn(policy["source"],rows[0])
        for title in ("Valorant","League of Legends"):
            self.assertTrue(CATALOG[title]["hold"])

    def test_status(self):
        self.assertEqual(len(CATALOG),16)
        data=dict(title="Fortnite",authorization_ref="fixture-only",reviewer="test",date="2025-01-01",
            commit="0"*40,game_build="00",os_build="00",environment="controlled-vm",policy_reviewed=True,
            stage=1,sessions=1,protocol="UDP",checks=dict.fromkeys(CHECKS[0],True),
            evidence_sha256="0"*64,blocked=False)
        self.assertEqual(validate(data),STAGES[1])
        for title in CATALOG:
            found=dict(data,title=title,stage=0,sessions=0,protocol="none",checks=dict.fromkeys(DETECTION,True))
            self.assertEqual(validate(found),"Application detected")
            for patch in ({"sessions":1},{"sessions":False},{"checks":{}},{"protocol":"UDP"},{"stage":1}):
                with self.assertRaises(ValueError):validate(dict(found,**patch))
        self.assertEqual(validate(dict(data,blocked=True)),"Known compatibility issue")
        for edit in ({"title":"Valorant"},{"checks":{}},{"payload":"do not retain"},{"stage":3},
                     {"sessions":False},{"policy_reviewed":False},{"authorization_ref":""}):
            with self.assertRaises(ValueError):validate(dict(data,**edit))
        full=dict(data,stage=3,sessions=3,checks=dict.fromkeys(set.union(*CHECKS),True))
        for title,policy in CATALOG.items():
            with self.subTest(title=title):
                trial=dict(full,title=title,environment="live-physical")
                if policy["hold"]:
                    with self.assertRaises(ValueError):validate(trial)
                else:
                    self.assertEqual(validate(trial),STAGES[3])
                self.assertEqual(validate(dict(trial,blocked=True)),"Known compatibility issue")
                for env in ("controlled-vm","controlled-physical"):
                    with self.assertRaises(ValueError):validate(dict(trial,environment=env))
        with self.assertRaises(ValueError):validate(full)
        self.assertEqual(validate(dict(full,environment="live-physical")),STAGES[3])
if __name__=="__main__":unittest.main()
