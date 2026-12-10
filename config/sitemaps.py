from django.contrib.sitemaps import Sitemap
from django.urls import reverse


class StaticSitemap(Sitemap):
    protocol = "https"

    def items(self):
        return ["salg:contact"]  # legg til andre offentlige sider her

    def location(self, item):
        return reverse(item)