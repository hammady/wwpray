from .bases import MasjidalWidgetSource


class HICCSource(MasjidalWidgetSource):
    def __init__(self):
        # the publishable key is the one in the widget on the masjid's website
        super().__init__(api_key='msj_pk_wYw2tcKdJq7U8AfuS_CYY87fqFMLmCrTErPSaa5__h8',
                         origin='https://miltonmasjid.com',
                         extra_jumas=['3:30 PM'], timezone='America/Toronto')
        self.name = 'HICC'
        self.display_name = 'HICC Masjid - Muslim Association of Milton'
        self.website = 'https://miltonmasjid.com/'
        self.address = '4269 Regional Road 25, Oakville, ON L6M 4E9'
        self.latitude = 43.4570552
        self.longitude = -79.8046367
