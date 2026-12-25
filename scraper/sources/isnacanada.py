from datetime import datetime

from .bases import Source


class ISNACanadaSource(Source):
    """Times come from the AJAX endpoint behind the masjid's own website."""

    _location_id = "1235"  # Islamic Centre of Canada (ICC)

    def __init__(self):
        super().__init__(
            "ISNACanada",
            url="https://www.isnacanada.com/wp-admin/admin-ajax.php",
            timezone="America/Toronto",
            http_method='POST'
        )
        self.display_name = 'ISNA Canada - ICC'
        self.website = 'https://www.isnacanada.com/'
        self.address = '2200 S Sheridan Way, Mississauga, ON L5J 2M4'
        self.latitude = 43.520569
        self.longitude = -79.650948

    def _fetch(self, action, **fields):
        response = self._http_method(
            self._url,
            data={"action": action, "location": self._location_id, **fields},
            timeout=(3.05, 6))
        response.raise_for_status()
        # The endpoint answers HTTP 200 with a bare "0" to requests it does
        # not understand, and reports missing data inside the JSON body.
        payload = response.json()
        if not isinstance(payload, dict) or not payload.get("success") \
                or payload["data"].get("response") != 200:
            raise Exception(f"Error from source: {self.name} - {action}: {payload}")
        return payload["data"]["result"]

    def request(self):
        today = self._get_current_time_in_timezone(self._timezone)
        # The endpoint only accepts a JavaScript-style date that has a time part
        date = today.strftime('%a %b %d %Y 00:00:00 GMT%z')
        self._response = {
            "times": self._fetch("isna_ajax_prayer_info", date=date)["times"],
            "location": self._fetch("isna_ajax_location_info"),
        }

    @staticmethod
    def _format_time(time_string):
        # "13:30:00" -> "1:30 PM"
        return datetime.strptime(time_string, "%H:%M:%S").strftime("%-I:%M %p")

    def parse(self):
        if self._response is None:
            raise Exception("No response set for source: " + self.name)

        times = self._response["times"]
        iqamas = self.generate_iqamas_output([
            self._format_time(times["dhuhr" if key == "zuhr" else key])
            for key in self._five_prayers
        ])

        location = self._response["location"]
        juma_times = [
            location[key]["prayer_time"]
            for key in sorted(location)
            if key.startswith("jummah") and location[key] and location[key].get("prayer_time")
        ]
        jumas = [f"{label} Prayer: {self._format_time(juma)}"
                 for juma, label in zip(juma_times, self._counter_labels)]

        return iqamas, jumas, self.parse_jumas(jumas)
