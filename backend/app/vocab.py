"""Hand-written vocabularies used by the rule-based checks.

Written from scratch for this project (general retail English); no third-party or
employer taxonomies.
"""

# Words that tell a reader what kind of thing a product is. Singular forms; the
# matcher also accepts simple plurals.
PRODUCT_NOUNS = set("""
shirt tshirt tee top crew crewneck henley turtleneck mockneck quarter zip blouse tank camisole cami polo sweater jumper cardigan hoodie sweatshirt pullover
jersey jacket coat blazer vest gilet parka anorak windbreaker raincoat trench puffer fleece
dress gown jumpsuit romper playsuit overall dungaree skirt skort
pant trouser jean denim chino legging jogger sweatpant short bermuda cargo
suit tuxedo kimono kaftan robe pajama pyjama nightgown nightie loungewear sleepwear
bra bralette brief boxer trunk thong underwear panty panties lingerie bodysuit slip sock tights hosiery
swimsuit bikini swimwear trunks rashguard boardshort
shoe sneaker trainer runner boot bootie sandal slide slipper loafer flat heel pump mule clog oxford brogue espadrille moccasin cleat
bag handbag tote backpack rucksack clutch crossbody satchel purse wallet pouch duffel duffle holdall briefcase luggage suitcase
hat cap beanie beret bucket scarf glove mitten belt tie bowtie
necklace pendant earring ring bracelet bangle anklet chain choker brooch charm cufflink jewelry jewellery
watch sunglass sunglasses eyeglass glasses frame strap band
serum cream moisturizer moisturiser cleanser toner essence mask lotion balm oil exfoliant scrub peel spf sunscreen
lipstick lip gloss liner mascara foundation concealer primer powder blush bronzer highlighter palette eyeshadow brow
shampoo conditioner treatment spray gel pomade wax mousse dye
perfume fragrance cologne parfum mist deodorant soap wash body bodywash bath bomb salt
razor blade trimmer brush comb toothbrush toothpaste floss
candle diffuser incense reed holder vase planter pot plant
mug cup glass tumbler bottle flask jug pitcher carafe teapot kettle
plate bowl dish platter tray saucer cutlery fork knife spoon chopstick
pan skillet wok saucepan stockpot dutch oven casserole bakeware sheet tin mold mould
blanket throw pillow cushion duvet quilt comforter sheet pillowcase sham towel bathrobe rug mat curtain
lamp light pendant sconce bulb chandelier lantern
chair stool bench sofa couch sectional table desk shelf bookcase cabinet dresser drawer nightstand bed mattress frame headboard ottoman
mirror clock frame print poster art canvas
organizer basket bin box storage hanger hook
coffee tea matcha espresso bean ground pod capsule
chocolate candy gummy snack bar cookie biscuit cracker chip crisp nut granola cereal oat
sauce seasoning spice rub salt pepper honey jam syrup oil vinegar
wine beer spirit gin vodka whiskey whisky rum tequila mezcal cider seltzer soda juice water drink beverage
protein supplement vitamin capsule tablet gummies powder collagen electrolyte
kit set bundle pack sampler gift card giftcard subscription box
headphone headphones earbud earbuds earphone speaker charger cable adapter case cover stand mount dock hub keyboard mouse
phone tablet laptop camera lens tripod battery powerbank
toy game puzzle doll plush figure block book journal notebook planner pen pencil marker sticker
leash collar harness treat food kibble chew bed crate
bike bicycle helmet ball racket bat glove mat dumbbell kettlebell weight
sneakers footwear apparel accessory tool drill saw hammer wrench screwdriver
bedding cushion linen apron napkin tablecloth runner placemat coaster
""".split())

MATERIAL_WORDS = set("""
cotton organic linen silk wool merino cashmere alpaca mohair angora leather suede nubuck vegan
polyester nylon spandex elastane lycra viscose rayon modal lyocell tencel bamboo hemp denim canvas
jersey fleece velvet satin chiffon tulle lace knit corduroy twill
gold silver sterling platinum brass copper steel stainless titanium aluminum aluminium
ceramic porcelain stoneware earthenware glass crystal wood wooden oak walnut teak maple acacia
marble stone concrete rubber silicone plastic recycled resin acrylic
wax soy beeswax coconut paraffin
ingredient ingredients formulated contains hyaluronic niacinamide retinol vitamin peptide ceramide
""".split())

FIT_DIMENSION_WORDS = set("""
fit fits fitted relaxed slim oversized tapered cropped inseam rise waist waistband
sizing measurements measure dimensions dimension cm mm inch inches ft height width depth diameter
weighs oz ml litre liter capacity grams kg lb lbs
""".split())

CARE_WORDS = set("""
care washable machine tumble iron bleach dishwasher microwave
refrigerate refrigeration shelf expires storage instructions directions apply application
""".split())

USE_WORDS = set("""
everyday daily occasion travel office gym running hiking training yoga outdoor indoor wedding beach
summer winter layering commute lounging sleep cooking baking brewing skincare haircare
sensitive oily
""".split())

# Option names that tell an agent nothing
GENERIC_OPTION_NAMES = {"title", "option", "option1", "option2", "option3", "option 1", "option 2", "option 3", "variant", "variants", "default"}

# Tags that are internal plumbing rather than descriptive
INTERNAL_TAG_MARKERS = ("::", "=>", "__", "{", "}", "http://", "https://")
