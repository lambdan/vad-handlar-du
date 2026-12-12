"""category rules and examples in the database

Seeded from the rules that used to be hardcoded in vhd/services/categories.py.
'hem' gets no rules: they were too broad.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-12 14:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0004'
down_revision: Union[str, Sequence[str], None] = '0003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SKIP_RULES = {"hem"}

# Order becomes rule_order: first hit wins.
RULES: list[tuple[str, list[str]]] = [
    ("pant", [r"^PANT\b", r"^DEPOSIT$", r"^\*?PANT "]),
    ("kassar", [r"PAPPERSKASSE", r"BÄRKASSE", r"PLASTKASSE", r"\bKASSE\b", r"\bPÅSE\b", r"BÄRPÅSE"]),
    ("hem", [r"KAFFEBRYGGARE", r"KAFFEMASKIN", r"ESPRESSOMASKIN", r"VATTENKOKARE", r"BRÖDROST",
             r"MIKROVÅG", r"ELVISP", r"STAVMIXER", r"BLENDER", r"DAMMSUG", r"STRYKJÄRN", r"HÅRTORK",
             r"GLÖDLAMPA", r"LED-LAMPA", r"LEDLAMPA", r"GRENUTTAG", r"FÖRLÄNGNINGSSLADD", r"LADDARE",
             r"USB", r"HÖRLUR", r"STEKPANNA", r"KASTRULL"]),
    ("kaffe-te", [r"MELLANROST", r"MÖRKROST", r"PRESSO", r"INTENZO", r"PREZZO", r"NESC", r"INSTANT", r"ULTRA GOLD",
                r"KAFFE", r"BRYGG", r"ESPRESSO", r"\bTE\b", r"TEPÅS", r"CAPPUCCINO", r"GOLD REFILL"]),
    ("mejeri", [r"LFRI CF", r"MELLAN \d", r"CREME FR", r"CR FRAICHE", r"GODARE", r"HERRGÅRD", r"NORRGOTT", r"GÅRDSGODA", r"FILEN\b", r"28%", r"\bLF\b.*%|%.*\bLF\b", r"CREAM CHEESE", r"PROT SHAKE",
                r"MJÖLK", r"MELLANMJ", r"STANDARDMJ", r"FILMJ", r"YOGHURT", r"\bOST\b", r"OSTEN",
                r"GOUDA", r"HUSHÅLLSOST", r"GRÄDD", r"SMÖR", r"BREGOTT", r"KESO", r"KVARG",
                r"CRÈME FRAICHE", r"CREME FRAICHE", r"\bÄGG\b", r"ÄGG ", r"FETAOST", r"MOZZARELLA",
                r"HALLOUMI", r"PARMESAN", r"MJÖLKDRYCK", r"HAVREDRYCK", r"OATLY", r"MILK"]),
    ("snacks-godis", [r"DAIM", r"DUBBEL\b", r"TUTTI FRUTTI", r"GOODIE", r"SMÅGODT", r"SUPERMIX", r"G&B", r"MALACO", r"JULESKUM", r"SURTBLANDAT", r"NON STOP", r"OSTRINGAR", r"SOURCREAM", r"RANCH", r"COOKIES", r"BROOKIE", r"CHUNKY MONKEY", r"MARSHMALLOW", r"PISTAGE", r"MANDEL", r"ÖGON", r"BAR CREAMY", r"EUCALYPTUS", r"KRISPIG", r"SPECTACU", r"PIGALL", r"JAPP", r"KANELBULL", r"BULLAR", r"SEMLOR", r"LÄNGD", r"KRANSAR", r"BUTIKSBAGERI", r"RUNDA KANEL", r"LEMONADE",
                r"CHIPS", r"CHOKLAD", r"GODIS", r"LÖSVIKT", r"MARABOU", r"CLOETTA", r"KEXCHOKLAD",
                      r"NÖTMIX", r"POPCORN", r"DIPMIX", r"DIPPMIX", r"\bOLW\b", r"ESTRELLA",
                      r"LAKRITS", r"TUGGUMMI", r"BILAR", r"DUBBLA STY", r"\bKEX\b", r"KAKOR",
                      r"GLASS", r"\bB&J\b", r"PIGGELIN", r"SNACKS", r"SALTSTÄNG", r"CHEEZ",
                      r"GOTT&BLANDAT", r"GOTTBLANDAT", r"POLLY", r"BUGG", r"MUNK", r"KANELBULLE"]),
    ("dryck", [r"ULTRA ROS", r"ENERGIDRYCK", r"LEWIS HAMILTON", r"JULMUST", r"GLÖGG", r"VITAMINDR", r"\bMAX\b", r"PERSIKA", r"ÅP\b",
                r"PEPSI", r"COCA", r"COLA", r"FANTA", r"SPRITE", r"\bLÄSK\b", r"MONSTER", r"RED BULL",
               r"ENERGY", r"VATTEN", r"LOKA", r"RAMLÖSA", r"JUICE", r"\bJOS\b", r"SAFT", r"CIDER",
               r"ÖL\b", r"\bZERO\b", r"ZOEGA", r"FESTIS", r"TROCADERO", r"NOCCO", r"CELSIUS"]),
    ("frukt-gront", [r"BANAN", r"ÄPPLE", r"PÄRON", r"APELSIN", r"CITRON", r"LIME", r"MANDARIN",
                     r"CLEMENTIN", r"VINDRUV", r"MELON", r"AVOKADO", r"TOMAT\b", r"TOMATER",
                     r"GURKA", r"PAPRIKA", r"LÖK\b", r"VITLÖK", r"POTATIS", r"MOROT", r"MORÖTTER",
                     r"SALLAD", r"ISBERG", r"SPENAT", r"BROCCOLI", r"BLOMKÅL", r"VITKÅL", r"ZUCCHINI",
                     r"CHAMPINJON", r"SVAMP", r"INGEFÄRA", r"KORIANDER", r"BASILIKA", r"PERSILJA",
                     r"FRISÉMIX", r"RUCCOLA", r"BÄR\b", r"BLÅBÄR", r"HALLON", r"JORDGUBB", r"KIWI",
                     r"MANGO", r"ANANAS", r"PURJO", r"SALLADSBUFF", r"SALLADSBAR", r"MAJS\b", r"ROTFRUKT"]),
    ("kott-fisk", [r"HOT DOG", r"KOLBASZ", r"PASTEJ", r"BLODPUDD", r"FAMFAV", r"KASSLER",
                r"KYCKLING", r"FÄRS\b", r"NÖTFÄRS", r"BLANDFÄRS", r"FLÄSK", r"BACON", r"KORV",
                   r"KOTLETT", r"SKINKA", r"SALAMI", r"PÅLÄGG", r"KÖTTBULL", r"KÖTTB", r"BIFF",
                   r"ENTRECOTE", r"OXFILE", r"KALKON", r"LAX", r"TORSK", r"SEJ\b", r"RÄKOR", r"TONFISK",
                   r"SILL", r"ANSJOVIS", r"KAVIAR", r"FISKPINN", r"HAMBURGARE", r"GRILLKORV",
                   r"KASSLER", r"FALUKORV", r"PRINSKORV", r"CHORIZO", r"MEDALJONG", r"FILÉ", r"FILE\b"]),
    ("brod", [r"ROAST ?N ?TOAST", r"WASA", r"KNÄCK", r"LEVAIN", r"LEVÄJN", r"PITEPALT", r"TREKANT", r"RÅGI", r"FRUKOSTBRÖD", r"TORT\b",
                r"BRÖD", r"\bBRÖD", r"LIMPA", r"FRALLA", r"FRALLOR", r"BAGUETTE", r"KNÄCKE", r"TORTILLA",
              r"WRAP", r"PITA", r"HAMBURGERBR", r"BRIOCHE", r"GIFFLAR", r"KAKA\b", r"TOSCA",
              r"CIABATTA", r"LANTBRÖD", r"ROSTBRÖD", r"SKORPOR", r"GROVA\b", r"LINGONGROVA", r"FRANSKA"]),
    ("fryst", [r"TONYS", r"X-?TRA ALLT", r"MARGHERITA", r"PEPPERONI", r"WOKMIX", r"VIND\.GRÖNA", r"FISHERMAN", r"BERRY MIX",
                r"PIZZA", r"FRYST", r"FRUSEN", r"\bGRANDIOSA\b", r"FISKGRATÄNG", r"PANNKAKOR",
               r"POMMES", r"STRIPS", r"WOK\b"]),
    ("fardigmat", [r"LASAGNE", r"PAD THAI", r"INST NOODL", r"SOYA MUSHROOM",
                r"LUNCH", r"MATLÅDA", r"THAIBOX", r"KEBAB", r"SUSHI", r"SALLADSBOX", r"PIROG",
                   r"PASTASALLAD", r"DAGENS", r"FÄRDIG", r"SNABBMAKARONER", r"NUDLAR", r"RAMEN",
                   r"MICRO", r"PIZZASLICE", r"BAGEL"]),
    ("skafferi", [r"KALLES", r"ARBOGA", r"TOMATPUR", r"AIOLI", r"BEARNAISE", r"SWEET CHILI", r"SIRAP", r"LINGON", r"GNOCCHI", r"RIGATONI", r"RUOTE", r"ROUTE", r"KANEL MALEN", r"JALAPE", r"CHILIMAYO", r"TRANBÄR", r"FRUKT MANDEL",
                r"PASTA", r"SPAGHETTI", r"MAKARON", r"RIS\b", r"JASMINRIS", r"BASMATI", r"MJÖL\b",
                  r"VETEMJÖL", r"SOCKER", r"SALT\b", r"PEPPAR", r"KRYDD", r"BULJONG", r"FOND\b",
                  r"OLJA", r"OLIVOLJA", r"VINÄGER", r"KETCHUP", r"SENAP", r"MAJONNÄS", r"DRESS",
                  r"SÅS\b", r"SÅSER", r"KROSS", r"PASSERADE", r"BÖNOR", r"LINSER", r"KIKÄRT",
                  r"HAVREGRYN", r"MÜSLI", r"MUSLI", r"FLINGOR", r"CORNFLAKES", r"SYLT", r"HONUNG",
                  r"JÄST", r"BAKPULVER", r"TACO", r"SALSA", r"CURRY", r"KOKOSMJÖLK", r"SOJA",
                  r"GOCHUJANG", r"KIMCHI", r"NUTELLA", r"JORDNÖTSSMÖR", r"KONSERV", r"OLIVER",
                  r"GURKMAJONN", r"SAMBAL", r"SRIRACHA", r"PESTO", r"FUSILLI", r"PENNE", r"NOODLE"]),
    ("hushall", [r"MASKINDISK", r"TOAPAPP", r"FRYSP", r"SPRAY",
                r"TOAPAPPER", r"HUSHÅLLSPAPPER", r"DISKMEDEL", r"TVÄTT", r"TVÄTTM", r"SKÖLJMEDEL",
                 r"TANDKRÄM", r"TANDBORST", r"SCHAMPO", r"SHAMPOO", r"DUSCH", r"BALSAM", r"TVÅL", r"DEODORANT",
                 r"BLÖJ", r"BATTERI", r"FRYSPÅSE", r"PLASTFOLIE", r"ALUFOLIE", r"BAKPLÅTSPAPPER",
                 r"SOPPÅS", r"AVFALLSPÅS", r"DISKSVAMP", r"STEARINLJUS", r"VÄRMELJUS", r"TABLETTER",
                 r"PLÅSTER", r"SERVETT", r"RENGÖRING", r"YES\b", r"MAKEUP", r"BINDA", r"TAMPONG"]),
]

EXAMPLES: dict[str, str] = {
    "mejeri": "mjölk, ost, yoghurt, smör, havredryck",
    "kott-fisk": "färs, kyckling, korv, lax, pålägg",
    "frukt-gront": "bananer, äpplen, tomater, sallad, potatis",
    "brod": "bröd, knäckebröd, tortilla, fikabröd",
    "skafferi": "pasta, ris, kryddor, såser, konserver",
    "fryst": "fryspizza, pommes, frysta grönsaker",
    "fardigmat": "matlådor, sushi, nudlar, lunch",
    "snacks-godis": "chips, godis, choklad, glass, tuggummi",
    "dryck": "läsk, juice, vatten, öl",
    "kaffe-te": "kaffe, te, kapslar",
    "hushall": "toapapper, diskmedel, schampo, tandkräm",
    "hem": "kaffebryggare, vattenkokare, lampor, laddare, köksredskap",
    "pant": "pant på flaskor och burkar",
    "kassar": "papperskassar, plastpåsar",
    "ovrigt": "allt som inte passar någon annanstans",
}


def upgrade() -> None:
    op.add_column("categories", sa.Column("examples", sa.Text(), nullable=False, server_default=""))
    op.add_column("categories", sa.Column("patterns", sa.Text(), nullable=False, server_default=""))
    op.add_column("categories", sa.Column("rule_order", sa.Integer(), nullable=False, server_default="100"))
    conn = op.get_bind()
    for slug, examples in EXAMPLES.items():
        conn.execute(sa.text("UPDATE categories SET examples = :e WHERE slug = :s"), {"e": examples, "s": slug})
    rules = [(slug, pats) for slug, pats in RULES if slug not in SKIP_RULES]
    for i, (slug, pats) in enumerate(rules):
        conn.execute(sa.text("UPDATE categories SET patterns = :p, rule_order = :o WHERE slug = :s"),
                     {"p": "\n".join(pats), "o": (i + 1) * 10, "s": slug})


def downgrade() -> None:
    op.drop_column("categories", "rule_order")
    op.drop_column("categories", "patterns")
    op.drop_column("categories", "examples")
