from .bases import TMASource


class AlfalahSource(TMASource):
    def __init__(self):
        super().__init__(masjid_id=14, timezone='America/Toronto')
        self.name = 'AlfalahICNA'
        self.display_name = 'Al Falah Islamic Centre'
        self.website = 'https://alfalahcentre.ca/'
        self.address = '391 Burnhamthorpe Rd E, Oakville, ON L6H 7B4'
        self.latitude = 43.503690
        self.longitude = -79.736310
