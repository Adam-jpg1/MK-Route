from review import CHECKS,validate,STAGES,CATALOG
import unittest

class Gates(unittest.TestCase):
    def test_status(self):
        self.assertEqual(len(CATALOG),6)
        data=dict(title="Fortnite",authorization_ref="fixture-only",reviewer="test",date="2025-01-01",
            commit="0"*40,game_build="00",os_build="00",environment="controlled-vm",policy_reviewed=True,
            stage=1,sessions=1,protocol="UDP",checks=dict.fromkeys(CHECKS[0],True),
            evidence_sha256="0"*64,blocked=False)
        self.assertEqual(validate(data),STAGES[1])
        self.assertEqual(validate(dict(data,blocked=True)),"Known compatibility issue")
        for edit in ({"title":"Valorant"},{"checks":{}},{"payload":"do not retain"},{"stage":3},
                     {"sessions":False},{"policy_reviewed":False},{"authorization_ref":""}):
            with self.assertRaises(ValueError):validate(dict(data,**edit))
        full=dict(data,stage=3,sessions=3,checks=dict.fromkeys(set.union(*CHECKS),True))
        with self.assertRaises(ValueError):validate(full)
        self.assertEqual(validate(dict(full,environment="live-physical")),STAGES[3])
if __name__=="__main__":unittest.main()
