"""The product catalog: prices, stock, colors and warranties as rows of the products table.

The bot reads it with the lookup_products tool (app/agent/tools.py), so an exact fact
like a price comes from a row, not from a text chunk found by similarity.
data/catalog/products.csv is the source of truth; load it with:

    python -m app.services.catalog data/catalog/products.csv

Loading upserts by sku and deletes the products that are no longer in the file.
"""
import csv
import logging
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from app.core.db import connect

log = logging.getLogger(__name__)

COLUMNS = ("sku", "name", "category", "price_mad", "stock", "color", "warranty_months",
           "description")
NUMBER_COLUMNS = ("price_mad", "stock", "warranty_months")
MAX_RESULTS = 5
# words that never identify a product
STOPWORDS = {
    "the", "a", "an", "of", "for", "and", "or", "do", "does", "you", "have", "is", "are",
    "price", "prices", "cost", "how", "much", "many", "stock", "available", "in", "with",
    "what", "which", "your", "any", "color", "colour", "warranty", "product", "products",
}
ALL_WORDS = {"all", "catalog", "catalogue", "everything", "list"}
# words that compare or limit prices: a query of a category plus these ("cheaper laptop",
# "smartphone under 1500") asks for the whole category
PRICE_WORDS = {
    "cheap", "cheaper", "cheapest", "expensive", "budget", "affordable", "low", "lower",
    "less", "more", "than", "under", "below", "over", "above", "between", "max", "maximum",
    "alternative", "alternatives", "other", "another", "similar", "option", "options",
    "model", "models", "mad", "dh", "dhs", "dirham", "dirhams",
}
# other names customers give a category (the singular of a word of the category's name)
CATEGORY_SYNONYMS = {"phone": "smartphone", "telephone": "smartphone", "mobile": "smartphone"}


class CatalogError(ValueError):
    """The CSV file cannot be loaded; nothing was written."""


@dataclass(frozen=True)
class Product:
    sku: str
    name: str
    category: str
    price_mad: int
    stock: int
    color: str
    warranty_months: int
    description: str = ""

    def text(self):
        """The product as the bot reads it: one fact per line."""
        stock = f"{self.stock} (in stock)" if self.stock > 0 else "0 (out of stock)"
        lines = [
            f"Product: {self.name} (code {self.sku})",
            f"Category: {self.category}",
            f"Price: {self.price_mad} MAD",
            f"Stock: {stock}",
            f"Color: {self.color} (the only color)",
            f"Warranty: {self.warranty_months} months",
        ]
        if self.description:
            lines.append(f"Description: {self.description}")
        return "\n".join(lines)


def read_csv(path):
    """The products of a CSV file, checked. Raises CatalogError on the first bad row."""
    products, seen = [], set()
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        missing = set(COLUMNS) - set(reader.fieldnames or ())
        if missing:
            raise CatalogError(f"{path}: missing columns {sorted(missing)}")
        for line, row in enumerate(reader, start=2):
            values = {k: (row[k] or "").strip() for k in COLUMNS}
            values["sku"] = values["sku"].upper()
            for key in ("sku", "name", "category", "color"):
                if not values[key]:
                    raise CatalogError(f"{path}:{line}: {key} is empty")
            for key in NUMBER_COLUMNS:
                if not values[key].isdigit():
                    raise CatalogError(f"{path}:{line}: {key} must be a whole number >= 0")
                values[key] = int(values[key])
            if values["sku"] in seen:
                raise CatalogError(f"{path}:{line}: sku {values['sku']} appears twice")
            seen.add(values["sku"])
            products.append(Product(**values))
    return products


def load(products):
    """Make the products table equal to `products`, in one transaction.
    Returns (upserted, deleted)."""
    with connect() as conn, conn.transaction():
        for p in products:
            conn.execute(
                "INSERT INTO products (sku, name, category, price_mad, stock, color, "
                "warranty_months, description) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (sku) DO UPDATE SET name = EXCLUDED.name, "
                "category = EXCLUDED.category, price_mad = EXCLUDED.price_mad, "
                "stock = EXCLUDED.stock, color = EXCLUDED.color, "
                "warranty_months = EXCLUDED.warranty_months, "
                "description = EXCLUDED.description, updated_at = now() "
                "WHERE (products.name, products.category, products.price_mad, products.stock, "
                "products.color, products.warranty_months, products.description) IS DISTINCT "
                "FROM (EXCLUDED.name, EXCLUDED.category, EXCLUDED.price_mad, EXCLUDED.stock, "
                "EXCLUDED.color, EXCLUDED.warranty_months, EXCLUDED.description)",
                (p.sku, p.name, p.category, p.price_mad, p.stock, p.color,
                 p.warranty_months, p.description),
            )
        deleted = conn.execute(
            "DELETE FROM products WHERE NOT (sku = ANY(%s))", ([p.sku for p in products],)
        ).rowcount
    return len(products), deleted


def all_products():
    with connect() as conn:
        rows = conn.execute(
            f"SELECT {', '.join(COLUMNS)} FROM products ORDER BY category, name"
        ).fetchall()
    return [Product(*row) for row in rows]


def categories(products=None):
    return sorted({p.category for p in (all_products() if products is None else products)})


def _words(query):
    words = re.findall(r"[a-z0-9]+", query.lower())
    return [w for w in words if w not in STOPWORDS]


def _score(product, words):
    """How well the query words name the product: a code counts most, then the name and
    the category, then the color and the description. A plural matches its singular."""
    name, category = product.name.lower(), product.category.lower()
    other = f"{product.color} {product.description}".lower()
    score = 0
    for word in words:
        forms = {word}
        if len(word) > 3 and word.endswith("s"):
            forms.add(word[:-1])
        if word.upper() == product.sku:
            score += 5
        elif any(re.search(rf"\b{re.escape(f)}", name) for f in forms):
            score += 3
        elif any(re.search(rf"\b{re.escape(f)}", category) for f in forms):
            score += 2
        elif any(re.search(rf"\b{re.escape(f)}", other) for f in forms):
            score += 1
    return score


def _singular(word):
    return word[:-1] if len(word) > 3 and word.endswith("s") else word


def _named_categories(words, products):
    """The categories the query names when it names nothing else (price words and
    numbers aside), else an empty set: "laptops", "cheaper laptop", "telephone"."""
    rest = [w for w in words if w not in PRICE_WORDS and not w.isdigit()]
    if not rest:
        return set()
    names = {c: {_singular(w) for w in re.findall(r"[a-z]+", c.lower())}
             for c in categories(products)}
    found = set()
    for word in rest:
        forms = {word, _singular(word)}
        forms |= {CATEGORY_SYNONYMS[f] for f in forms if f in CATEGORY_SYNONYMS}
        hits = {c for c, words_of_c in names.items() if forms & words_of_c}
        if not hits:
            return set()
        found |= hits
    return found


def lookup(query):
    """The products that best match the query, best first (at most MAX_RESULTS); every
    product of a category, cheapest first, when the query only names categories (so
    "a cheaper laptop" sees every laptop); or the whole catalog when the query asks for
    it. A small catalog is scored in Python; a large one would use Postgres full-text
    search instead."""
    products = all_products()
    words = _words(query)
    if not words or ALL_WORDS & set(words):
        return products
    named = _named_categories(words, products)
    if named:
        return sorted((p for p in products if p.category in named),
                      key=lambda p: (p.category, p.price_mad, p.name))
    scored = [(_score(p, words), p) for p in products]
    best = max((s for s, _ in scored), default=0)
    if best == 0:
        return []
    # keep the products as good as the best one, or close: "H2" alone, not every headphone
    return [p for s, p in sorted(scored, key=lambda sp: -sp[0]) if s >= best - 1][:MAX_RESULTS]


def lookup_text(query):
    """lookup() as text for the bot, and the product texts (the facts it may use)."""
    text, texts, _ = lookup_results(query)
    return text, texts


def lookup_results(query):
    """lookup_text() and the products found (an empty list when nothing matches)."""
    found = lookup(query)
    if not found:
        listed = ", ".join(categories())
        note = (f'No product in the catalog matches "{query}". The store sells only these '
                f"categories: {listed}.")
        return note, [note], []
    texts = [p.text() for p in found]
    return "\n\n".join(texts), texts, found


def main(argv):
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    path = Path(argv[1] if len(argv) > 1 else "data/catalog/products.csv")
    upserted, deleted = load(read_csv(path))
    log.info("catalog: %s products loaded from %s, %s removed", upserted, path, deleted)


if __name__ == "__main__":
    main(sys.argv)
