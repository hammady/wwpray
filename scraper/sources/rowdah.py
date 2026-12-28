from .bases import PrayerTimeDisplaySource


class RowdahSource(PrayerTimeDisplaySource):
    def __init__(self):
        super().__init__(masjid_code='RWC003', timezone='America/Toronto')
        self.name = 'Rowdah'
        self.display_name = 'Rowdah Centre'
        self.website = 'https://www.rowdahcentre.ca/'
        self.address = '6535 Millcreek Drive, Unit 61, Mississauga, ON L5N 6C1'
        self.latitude = 43.59295
        self.longitude = -79.7448949
