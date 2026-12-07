import unittest
from pdc import normalize, checks, judge

def role(rid, pid, lid, codes, phone):
    return {"resourceType": "PractitionerRole", "id": rid, "practitioner": {"reference": f"Practitioner/{pid}"},
            "location": [{"reference": f"Location/{lid}"}],
            "specialty": [{"coding": [{"code": c} for c in codes]}],
            "telecom": [{"system": "phone", "value": phone}]}

def pract(pid, npi, first, last):
    return {"resourceType": "Practitioner", "id": pid,
            "identifier": [{"system": "http://hl7.org/fhir/sid/us-npi", "value": npi}],
            "name": [{"family": last, "given": [first]}]}

def loc(lid, line, z):
    return {"resourceType": "Location", "id": lid, "address": {"line": [line], "city": "New York", "state": "NY", "postalCode": z}}

def nrec(npi, first, last, line, z, phone, codes, deact=None, other=()):
    return {"number": npi, "enumeration_type": "NPI-1",
            "basic": {"first_name": first, "last_name": last, "deactivation_date": deact},
            "other_names": [{"last_name": o} for o in other],
            "taxonomies": [{"code": c, "desc": c} for c in codes],
            "addresses": [{"address_purpose": "LOCATION", "address_1": line, "postal_code": z, "state": "NY", "telephone_number": phone}]}

class T(unittest.TestCase):
    def setUp(self):
        locs = {f"L{i}": loc(f"L{i}", f"{i} Main Street Suite 4", "10016") for i in range(1, 8)}
        locs["LX"] = loc("LX", "500 Park Avenue", "10022")
        roles = [role("R1", "P1", "L1", ["207R00000X"], "212-555-0101"),
                 role("R2", "P2", "L1", ["2084P0800X"], "212-555-0102"),
                 role("R3", "P3", "LX", ["207Q00000X"], "212-555-9999"),
                 role("R4", "P4", "L1", ["207Q00000X"], "212-555-0104")]
        roles += [role(f"S{i}", "P5", f"L{i}", ["103T00000X"], "212-555-0105") for i in range(1, 8)]
        practs = {"P1": pract("P1", "1111111111", "Ann", "Lee"), "P2": pract("P2", "2222222222", "Bo", "Kim"),
                  "P3": pract("P3", "3333333333", "Cy", "Diaz"), "P4": pract("P4", "4444444444", "Di", "Roe"),
                  "P5": pract("P5", "5555555555", "Ed", "Fox")}
        self.ls = normalize.listings(roles, practs, locs)
        raw = {"1111111111": nrec("1111111111", "ANN", "LEE", "1 Main St Ste 9", "10016", "2125550101", ["207R00000X"]),
               "2222222222": nrec("2222222222", "BO", "KIM", "1 Main St", "10016", "2125550102", ["2084P0800X"], deact="2024-01-02"),
               "3333333333": nrec("3333333333", "CY", "DIAZ", "9 Elm St", "10003", "2125551111", ["207Q00000X"]),
               "4444444444": nrec("4444444444", "ZED", "ROE", "1 Main St", "10016", "2125550104", ["207Q00000X"]),
               "5555555555": nrec("5555555555", "ED", "FOX", "1 Main St", "10016", "2125550105", ["103T00000X"])}
        self.nv = {k: normalize.nppes_view(v) for k, v in raw.items()}

    def codes(self, flags, lid):
        return {f["code"] for f in flags.get(lid, [])}

    def test_checks(self):
        flags, amb, unconf = checks.run(self.ls, self.nv)
        self.assertEqual(self.codes(flags, "R1@L1"), set())            # suite and suffix noise ignored
        self.assertIn("NPI_DEACTIVATED", self.codes(flags, "R2@L1"))
        self.assertIn("R3@LX", unconf)                                   # same state, other site: counted, not queued
        self.assertIn(("R4@L1", "name"), amb)                         # last name matches, first does not
        self.assertIn("MANY_SITES", self.codes(flags, "S1@L1"))

    def test_parse(self):
        self.assertEqual(judge.parse('x {"verdict":"same","reason":"r"} y')["verdict"], "same")
        self.assertEqual(judge.parse("nope")["verdict"], "unclear")

if __name__ == "__main__":
    unittest.main()
