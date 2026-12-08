from .bases import MasjidBoxSource

class DarFoundationSource(MasjidBoxSource):
    def __init__(self):
        super().__init__(
            masjid_id="msj_z2kl8o7p65",
            timezone="America/Toronto"
        )
        self.name = "DarFoundation"
        self.display_name = 'Dar Foundation'
        self.website = 'https://darfoundation.com/'
        self.address = '485 Morden Rd, Oakville, ON, L6K 3W6'
        self.latitude = 43.441880
        self.longitude = -79.695510
