from .base import Source


class MasjidalWidgetSource(Source):
    """A masjid that embeds Masjidal's <masjidal-widget> on its website.

    The key is the publishable one from that page. The API only accepts it
    with the Origin of the masjid's website, and answers with the timings of
    the masjid the key belongs to.
    """

    def __init__(self, api_key, origin, timezone, extra_jumas=[]):
        today = Source._get_current_time_in_timezone(timezone).date().isoformat()
        super().__init__("Masjidal", headers={
            # the API rejects requests that do not name its version here
            "Accept": "application/vnd.masjidal.com.v1+json",
            "x-api-key": api_key,
            "Origin": origin,
        }, url=f"https://api.masjidal.com/timings?start_date={today}&end_date={today}",
        timezone=timezone)
        self._extra_jumas = extra_jumas

    def parse(self):
        if self._response is None:
            raise Exception("No response set for source: " + self.name)
        timings = self._response.json()["data"]["timings"]
        if not timings:
            raise Exception("No timings for today from source: " + self.name)
        iqama = timings[0]["iqamah"]

        # unused slots are "N/A"
        def value(key):
            time = iqama.get(key)
            return None if time in (None, "", "N/A") else time

        missing = [key for key in self._five_prayers if value(key) is None]
        if missing:
            raise Exception(f"No iqama from source: {self.name} for: {', '.join(missing)}")
        iqamas = self.generate_iqamas_output([value(key) for key in self._five_prayers])

        juma_times = [value(key) for key in ("jummah1", "jummah2", "jummah3") if value(key)]
        if not juma_times:
            raise Exception("No jumuah times from source: " + self.name)

        jumas = [f"{label} Prayer: {time}"
                 for time, label in zip(juma_times + self._extra_jumas, self._counter_labels)]

        return iqamas, jumas, self.parse_jumas(jumas)
