from .base import Source
from datetime import datetime
import os


class MasjidBoxSource(Source):
    """Iqama and Jumu'ah times from the official Masjidbox API.

    https://hub.masjidbox.com
    """

    API_URL = "https://hub.masjidbox.com/v1"

    def __init__(self, masjid_id, timezone):
        super().__init__(
            "MasjidBox",
            headers={"Authorization": f"Bearer {os.environ.get('MASJIDBOX_API_KEY', '')}"},
            # today and the next 6 days, in the masjid's timezone
            url=f"{self.API_URL}/masjids/{masjid_id}/prayer-times/weekly",
            timezone=timezone)
        # shown on the website next to the times
        self.attribution = {
            "text": "Prayer times provided by Masjidbox",
            "short_text": "Times: Masjidbox",
            "url": "https://masjidbox.com",
            "report_url": f"https://hub.masjidbox.com/report/{masjid_id}",
        }

    @staticmethod
    def _format_time(time_string):
        # "13:05" -> "1:05 PM"
        return datetime.strptime(time_string, "%H:%M").strftime("%-I:%M %p")

    def parse(self):
        if self._response is None:
            raise Exception("No response set for source: " + self.name)

        body = self._response.json()
        links = body.get("links") or {}
        if links.get("report"):
            self.attribution["report_url"] = links["report"]
        if links.get("claim"):
            self.attribution["claim_url"] = links["claim"]

        days = body["data"]
        today = self._get_current_time_in_timezone(self._timezone).date().isoformat()
        prayers = next((day["prayers"] for day in days if day["date"] == today), None)
        if prayers is None:
            raise Exception(f"No times for {today} from source: {self.name}")

        iqama_times = []
        for key in self._five_prayers:
            iqama = prayers["dhuhr" if key == "zuhr" else key]["iqamah"]
            if iqama is None:
                raise Exception(f"No {key} iqama from source: {self.name}")
            iqama_times.append(self._format_time(iqama))

        # the first Friday of the week carries the Jumu'ah times
        jumuah = next((day["jumuah"] for day in days if day.get("jumuah")), [])
        jumas = [f"{label} Prayer: {self._format_time(time)}"
                 for time, label in zip(jumuah, self._counter_labels)]

        return self.generate_iqamas_output(iqama_times), jumas, self.parse_jumas(jumas)
