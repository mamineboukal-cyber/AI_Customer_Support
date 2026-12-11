import numpy as np
from sentence_transformers import SentenceTransformer
from app.embeddings.embedding import _prefixes
P=["Question: loyalty program\nAnswer: Yes: after your third order you get 10% off every order.",
"Wireless Headphones X1. Price: 499 MAD. Stock: 12. Colors: black, white.",
"Mechanical Keyboard K1. Price: 699 MAD. Stock: 8. Warranty: 12 months.",
"Delivery takes 2 to 4 working days across Morocco. Delivery is free above 500 MAD.",
"Payment: cash on delivery or credit/debit card.",
"Returns are accepted within 7 days if the product is unused and in its box."]
for name in ["BAAI/bge-small-en-v1.5","intfloat/multilingual-e5-small","sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"]:
    m=SentenceTransformer(name); q,p=_prefixes(name)
    for query in ["Do regular customers get rewards or points?","loyalty points rewards"]:
        s=m.encode([q+query],normalize_embeddings=True)@m.encode([p+x for x in P],normalize_embeddings=True).T
        print(name, query, np.round(s[0],3))
