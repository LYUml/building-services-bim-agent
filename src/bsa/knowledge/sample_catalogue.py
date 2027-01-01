"""Pinned buildingSMART examples and their attribution, independent of network access."""

from urllib.parse import quote


REVISION = "31eb1dd0a0406fb9ebf0ebd823b48e1ec95afc08"
REPO = "buildingsmart-community/Community-Sample-Test-Files"
SOURCE = f"https://github.com/{REPO}/tree/{REVISION}"
CREDITS = {
    "clinic": 'BSI (2020) "Medical-Dental Test Files," buildingSMART International',
    "duplex": 'BSI (2020) "Duplex Apartment Test Files," buildingSMART International',
    "esplan": "© Esplan, http://www.esplan.ee/en",
}
SAMPLES = {
    "esplan-architecture": ("esplan", "Esplanades/1807_EP_AR_v18.ifc",
                            "b97db10a2cb679a6543ccf4e34cfa8e77753f14e67f51b403e6cd9a819e3748f"),
    "clinic-hvac": ("clinic", "Medical-Dental Clinic/Clinic_HVAC.ifc",
                    "39c88a79f48fbe56da86afb0fb3ebd188f8930df3df7dbfbd9ecaa535aaeab9b"),
    "clinic-architecture": ("clinic", "Medical-Dental Clinic/Clinic_Architectural.ifc",
                            "2ac970ce065ecac4e0c9e5f453a257169e90d0067f419b7e33533a64ef837880"),
    "duplex-architecture": ("duplex", "Duplex Apartment/Duplex_A_20110907.ifc",
                            "b347a2c8aa8fff6db896a4417a9c50c22ac0ccd7c5cfc22b99b8d29336c606ed"),
    "duplex-mep": ("duplex", "Duplex Apartment/Duplex_MEP_20110907.ifc",
                   "13976a8e223f177a6d7123679e4b02e750cd90c13f7bb20c593be125d9407119"),
}


def attribution(family, path):
    folder = quote("IFC 2.3.0.1 (IFC 2x3)/" + path.split("/")[0])
    return (f"{CREDITS[family]}. {SOURCE}/{folder} · https://creativecommons.org/licenses/by/4.0/ · "
            "Original IFC unchanged. BSA derived room geometry and distribution relationships.")
