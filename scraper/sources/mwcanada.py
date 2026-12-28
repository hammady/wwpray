import re

from .bases import HTMLSource


class MWCanadaSource(HTMLSource):
    def __init__(self):
        super().__init__("MWCanada", headers={
            "Accept": "text/html",
        }, url="https://mwcanada.org/prayer-times/",
        timezone="America/Toronto")
        self.display_name = 'Al-Abbas Musallah (MW Canada)'
        self.website = 'https://mwcanada.org/prayer-times/'
        self.address = '3490 Mavis Rd, Mississauga, ON L5C 1T8'
        self.latitude = 43.5751528
        self.longitude = -79.6493034

    def parse(self):
        soup = super().parse()

        # each time has its own box, with the label as a heading above it
        times = {}
        for heading in soup.select("h2.elementor-heading-title"):
            box = heading.find_parent("div", class_="e-con")
            value = box.select_one("p.elementor-heading-title") if box else None
            if value is not None:
                times[heading.get_text(strip=True).lower()] = value.get_text(strip=True)

        # the site calls zuhr "Dhuhr", and Maghrib is taken as written, i.e. "Sunset"
        labels = ["dhuhr" if key == "zuhr" else key for key in self._five_prayers]
        missing = [label for label in labels if not times.get(label)]
        if missing:
            raise Exception(f"No {', '.join(missing)} iqama found for source: {self.name}")
        iqamas = self.generate_iqamas_output([times[label] for label in labels])

        jumas = []
        for label, value in times.items():
            match = re.fullmatch(r"friday salah - (\d+)\s*(?:st|nd|rd|th) jumm?u?ah?", label)
            if match and value:
                jumas.append((int(match.group(1)), value))
        if not jumas:
            raise Exception("No jumuah times found for source: " + self.name)
        jumas = [f"{self._counter_labels[number - 1]} Prayer: {value}" for number, value in sorted(jumas)]

        return iqamas, jumas, self.parse_jumas(jumas)
