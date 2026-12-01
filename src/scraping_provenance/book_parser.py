from urllib.parse import urljoin

from bs4 import BeautifulSoup


def parse_page(html: bytes, url: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    books = []

    for product in soup.select("article.product_pod"):
        link = product.select_one("h3 a")
        price = product.select_one(".price_color")

        if link is None or price is None:
            raise ValueError("Missing book link or price")

        title = link.get("title")
        href = link.get("href")

        if not isinstance(title, str) or not isinstance(href, str):
            raise ValueError("Missing book title or URL")

        books.append({
            "title": title,
            "url": urljoin(url, href),
            "price": price.get_text(strip=True),
        })

    return books