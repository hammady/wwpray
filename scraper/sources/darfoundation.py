from .bases import HTMLSource

class DarFoundationSource(HTMLSource):
    def __init__(self):
        # darfoundation.com shows its times through this Muslimoon widget
        super().__init__("DarFoundation", headers={
            "Accept": "text/html",
        }, url="https://muslimoon.online/embed/dar-foundation/prayer-times",
        timezone="America/Toronto")
        self.display_name = 'Dar Foundation'
        self.website = 'https://darfoundation.com/'
        self.address = '485 Morden Rd, Oakville, ON, L6K 3W6'
        self.latitude = 43.441880
        self.longitude = -79.695510

    def parse(self):
        soup = super().parse()

        # one cell per prayer (plus Shuruq, which has no iqama)
        cells = {}
        for cell in soup.select("div.ew-ptgrid-cell"):
            name = cell.select_one("div.name").text.strip().lower()
            iqama = cell.select_one("div.iqamah")
            cells[name] = iqama.text.strip() if iqama else ""

        # the widget calls zuhr "Dhuhr"
        iqamas = self.generate_iqamas_output(
            [cells["dhuhr" if key == "zuhr" else key] for key in self._five_prayers]
        )

        juma_times = [
            time.text.strip()
            for time in soup.select("div.ew-ptgrid-jummah div.ses span.v")
        ]
        if not juma_times:
            raise Exception("No jumuah times found for source: " + self.name)
        jumas = [f"{label} Prayer: {value}"
                 for value, label in zip(juma_times, self._counter_labels)]

        return iqamas, jumas, self.parse_jumas(jumas)
