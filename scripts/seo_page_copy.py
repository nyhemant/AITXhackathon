"""Approved SEO copy (title, meta description, H1, visible intro) for 13 KidZooKit pages.

Source: docs/seo/seo-proposals.csv. Used by generate_bdo_seo.py and the static page patcher.

2026-10-28: for animal / sea-life card pages, title + description now come from
generate_bdo_seo.animal_card_seo() ("<Animal> Facts for Kids: ..."); only the h1/intro
below are still used for the four card entries.
"""

PAGE_COPY = {'/field-pack/virtual-field-trip/': {'title': 'Virtual Field Trip for Kids: Live Cams & Films | '
                                              'KidZooKit',
                                     'description': 'Take a virtual field trip: watch live '
                                                    'animal cams and short films at the zoo, '
                                                    'aquarium, museum, and parks. No signup, works '
                                                    'on a phone.',
                                     'h1': 'Virtual Field Trip for Kids',
                                     'intro': 'Take a virtual field trip with live cams and '
                                              'short films. Visit zoo stops like Flamingo Lagoon '
                                              'and Panda House, aquarium stops like Octopus Den '
                                              'and Jelly Drift, plus museum and science stops. No '
                                              'signup, and it works on a phone.'},
 '/field-pack/kenai-fjords/': {'title': 'Kenai Fjords for Kids: Explore at Home or Print a Hunt | '
                                        'KidZooKit',
                               'description': 'Explore Kenai Fjords National Park in Seward with '
                                              'kids: stops like Exit Glacier, animal cards, talk '
                                              'prompts, photos, and an optional printable hunt.',
                               'h1': 'Kenai Fjords National Park for Kids',
                               'intro': 'Explore Kenai Fjords National Park from home or on a '
                                        'visit. Start at the Seward visitor center, then look at '
                                        'Exit Glacier and meet animals you might see, like sea '
                                        'otters and puffins, from a boat. Sightings are never '
                                        'promised, so keep a long, quiet distance.'},
 '/field-pack/cards/puffin/': {'title': 'Puffin for Kids: Animal Card, Quiz & Talk Prompts | '
                                        'KidZooKit',
                               'description': 'Meet the puffin: a black-and-white seabird with a '
                                              'big colorful bill. Kids animal card with '
                                              'photo, quick tips, a quiz, and a printable page.',
                               'h1': 'Puffin Animal Card for Kids',
                               'intro': 'The puffin is a black-and-white seabird with a big '
                                        'colorful bill, nicknamed the clown of the sea. Puffins '
                                        'nest in burrows on rocky islands and cliffs. Read the '
                                        'quick tips, try the quiz, or print the card.'},
 '/field-pack/cards/giant-panda/': {'title': 'Giant Panda for Kids: Animal Card, Quiz & Talk '
                                             'Prompts | KidZooKit',
                                    'description': 'Meet the giant panda, a black-and-white bear '
                                                   'that loves bamboo. Kids animal card with '
                                                   'photo, quick tips, a quiz, and a printable '
                                                   'page.',
                                    'h1': 'Giant Panda Animal Card for Kids',
                                    'intro': 'The giant panda is a bear with a black-and-white '
                                             'coat that eats almost nothing but bamboo. Wild '
                                             'pandas live in mountain forests in China and spend '
                                             'much of the day eating. Read the quick tips, try the '
                                             'quiz, or print the card.'},
 '/field-pack/cards/octopus/': {'title': 'Octopus for Kids: Animal Card, Quiz & Talk Prompts | '
                                         'KidZooKit',
                                'description': 'Meet the octopus: eight arms, soft body, and '
                                               'master of hide-and-seek. Kids animal card '
                                               'with photo, quick tips, a quiz, and a printable '
                                               'page.',
                                'h1': 'Octopus Animal Card for Kids',
                                'intro': 'An octopus is a soft-bodied sea animal with eight '
                                         'sucker-lined arms. It can change color to hide and '
                                         'squeeze through tiny gaps. Read the quick tips, try the '
                                         'quiz, or print the card.'},
 '/field-pack/cards/african-elephant/': {'title': 'African Elephant for Kids: Animal Card, Quiz & '
                                                  'Prompts | KidZooKit',
                                         'description': 'Meet the African elephant, the largest '
                                                        'living land animal. Kids card with '
                                                        'photo, quick tips, a quiz, and a '
                                                        'printable page.',
                                         'h1': 'African Elephant Animal Card for Kids',
                                         'intro': 'The African elephant is the largest living land '
                                                  'animal. It eats plants and uses its trunk to '
                                                  'grab, drink, spray, and smell. A baby elephant '
                                                  'is called a calf. Read the quick tips, try the '
                                                  'quiz, or print the card.'},
 '/field-pack/san-diego-zoo/': {'title': 'San Diego Zoo for Kids: Animal Cards & Printable Hunt | '
                                         'KidZooKit',
                                'description': 'San Diego Zoo for kids: panda, koala, and elephant '
                                               'cards, talk prompts, and a printable hunt. Use it '
                                               'at home or on your visit. No signup.',
                                'h1': 'San Diego Zoo for Kids',
                                'intro': 'Plan a San Diego Zoo visit with kids, or explore from '
                                         'home. Start with giant pandas at Panda Ridge, then '
                                         'koalas in Outback and African elephants at Elephant '
                                         'Odyssey. Use the cards and talk prompts, or print a '
                                         'hunt.'},
 '/field-pack/yellowstone/': {'title': 'Yellowstone for Kids: Explore at Home or Print a Hunt | '
                                       'KidZooKit',
                              'description': 'Yellowstone National Park for kids: Old Faithful and '
                                             'geyser stops, American bison and elk cards, talk '
                                             'prompts, and an optional printable hunt.',
                              'h1': 'Yellowstone National Park for Kids',
                              'intro': 'Explore Yellowstone National Park from home or on a visit. '
                                       'Stops include Old Faithful, the basin boardwalk loop, and '
                                       'Castle Geyser; stay on boardwalks only. Meet animals like '
                                       'American bison and elk, and keep a long distance from '
                                       'wildlife.'},
 '/field-pack/zoos/': {'title': 'Zoos for Kids: Animal Cards & Printable Hunts | KidZooKit',
                       'description': 'Find a zoo near you: animal cards, talk prompts, and a '
                                      'printable scavenger-style hunt for each zoo. Dallas, San '
                                      'Diego, Bronx, Houston, and more.',
                       'h1': 'Zoos for Kids',
                       'intro': 'Pick a zoo and get animal cards, talk prompts, and a printable '
                                'hunt for your visit, or explore from home. Start with Dallas Zoo, '
                                'San Diego Zoo, Bronx Zoo, Smithsonian National Zoo, Houston Zoo, '
                                'or Fort Worth Zoo.'},
 '/field-pack/national-parks/': {'title': 'Parks for Kids: Explore at Home or Print a Hunt | '
                                          'KidZooKit',
                                 'description': 'Park pages for kids: Yellowstone, Grand Canyon, '
                                                'Yosemite, Zion, and more. Talk prompts, animal '
                                                'cards, and printable hunts.',
                                 'h1': 'Parks for Kids',
                                 'intro': 'Pick a park to explore with kids at home or on a visit. '
                                          'Start with Yellowstone, Grand Canyon, Yosemite, Zion, '
                                          'Acadia, or Rocky Mountain, each with talk prompts and a '
                                          'printable hunt.'},
 '/field-pack/aquariums/': {'title': 'Aquariums for Kids: Animal Cards & Printable Hunts | '
                                     'KidZooKit',
                            'description': 'Aquarium pages for kids: Georgia Aquarium, Monterey '
                                           'Bay, Shedd, and more. Talk prompts, animal cards, and '
                                           'printable hunts.',
                            'h1': 'Aquariums for Kids',
                            'intro': 'Pick an aquarium to explore with kids at home or on a visit. '
                                     'Start with Georgia Aquarium, Monterey Bay Aquarium, '
                                     "Children's Aquarium Dallas, or Shedd Aquarium for talk "
                                     'prompts and a printable hunt.'},
 '/field-pack/cards/': {'title': 'Animal Cards for Kids: Photos, Quizzes & Talk Prompts | '
                                 'KidZooKit',
                        'description': 'Animal cards for kids with photos, talk prompts, '
                                       'quick tips, and quizzes. Pick an animal, learn, and print '
                                       'the card.',
                        'h1': 'Animal Cards for Kids',
                        'intro': 'KidZooKit is a printable zoo, aquarium, and museum field '
                                 'trip kit and animal study cards with quizzes, for kids about '
                                 '4–8. Pick an animal card to get a photo, quick tips, a quiz, '
                                 'and talk prompts for a visit or a quiet afternoon at home. '
                                 'Every card has a printable page, and black and white is '
                                 'fine.'},
 '/field-pack/': {'title': 'Find a Zoo, Aquarium, Museum or Park for Kids | KidZooKit',
                  'description': 'Find a zoo, aquarium, museum, or park to explore with kids. '
                                 'Animal cards, talk prompts, and printable hunts for each place. '
                                 'No signup.',
                  'h1': 'Find a Place to Explore with Kids',
                  'intro': 'KidZooKit is a printable zoo, aquarium, and museum field '
                           'trip kit and animal study cards with quizzes, for kids about '
                           '4–8. Choose a zoo, aquarium, museum, or park and get animal '
                           'cards, talk prompts, and a printable hunt for your visit. Or '
                           'explore from home with live cams and short films.'}}

# 2026-10-23: museums hub gets "<Nav> for Kids" + a visible intro like the other hubs.
# Title/description: same text as TYPE_LANDINGS. scripts/hub_photos.py writes the same H1/intro.
# 2026-10-28: descriptive title (was "Museums · KidZooKit") and a 152-char description (was 157).
PAGE_COPY["/field-pack/museums/"] = {
    "title": "Museums for Kids: Talk Prompts & Printable Hunts | KidZooKit",
    "description": (
        "Museums for kids: dinosaur halls, rockets, hands-on science and children's museums "
        "like AMNH, Perot and Air and Space. Talk prompts and printable hunts."
    ),
    "h1": "Museums for Kids",
    "intro": (
        "Pick a museum for a kid-sized plan: dinosaur halls, space and rockets, hands-on science "
        "and children's museums, each with talk prompts and a printable sheet for your visit."
    ),
}


# 2026-11-04: titles trimmed to <=60 chars, leading with the search phrase.
PAGE_COPY["/field-pack/cards/"]["title"] = 'Animal Cards for Kids: Photos & Quizzes | KidZooKit'
PAGE_COPY["/field-pack/aquariums/"]["title"] = 'Aquariums for Kids: Animal Cards & Hunts | KidZooKit'

# 2026-11-04: thin venue/feature card titles ("Art Lab — KidZooKit") get context
# already on the card. Used by generate_bdo_seo.py for non-animal cards.
CARD_TITLES = {'cm-art-lab': "Art Lab for Kids: Children's Museum Card | KidZooKit", 'cm-imaginarium': "Imaginarium for Kids: Children's Museum Card | KidZooKit", 'cm-makery': "Creative Makery for Kids: Children's Museum | KidZooKit", 'cm-outdoor': "Outdoor Area for Kids: Children's Museum Card | KidZooKit", 'cm-toddler-garden': "Toddler Garden for Kids: Children's Museum | KidZooKit", 'cm-woven': "Woven Wonders for Kids: Children's Museum | KidZooKit", 'sci-aquarium-zone': 'Aquarium Zone for Kids: Science Museum Card | KidZooKit', 'sci-astronaut': 'Astronaut Life for Kids: Science Museum Card | KidZooKit', 'sci-dinosaur': 'Dinosaur Hall for Kids: Science Museum Card | KidZooKit', 'sci-hands-on': 'Hands-on Lab for Kids: Science Museum Card | KidZooKit', 'sci-mammal-hall': 'Mammal Hall for Kids: Science Museum Card | KidZooKit', 'sci-rainforest': 'Rainforest Dome for Kids: Science Museum | KidZooKit', 'sci-rocket': 'Rockets & Launch for Kids: Science Museum | KidZooKit', 'cuyahoga-towpath': 'Towpath Trail for Kids: Cuyahoga Valley | KidZooKit'}

# 2026-11-16 weekly: one page per big scavenger-hunt query. Facts: official calacademy.org
# exhibit pages (evidence: kidzookit-loop/weekly-2026-11-16/evidence-v1.md).
PAGE_COPY["/field-pack/cal-academy/"] = {
    "h1": "San Francisco Science Museum Scavenger Hunt: California Academy of Sciences",
    "intro": (
        "Looking for a science museum scavenger hunt in San Francisco? The California Academy "
        "of Sciences has an aquarium, a planetarium, a rainforest and a natural history museum "
        "under one roof. Print the hunt below and tick off the Osher Rainforest, the Philippine "
        "Coral Reef, the penguins and the Morrison Planetarium."
    ),
}


# 2026-11-16 unfreeze (A): Heymant lifted the scavenger-test freeze on Nov 15. Same
# treatment as cal-academy. Facts: official pages logged in weekly-2026-11-16/evidence-v1.md.
PAGE_COPY["/field-pack/museum-of-science-industry-chi/"] = {
    "h1": "Chicago Science Museum Scavenger Hunt: Museum of Science and Industry",
    "intro": (
        "Looking for a science museum scavenger hunt in Chicago? The Griffin Museum of Science "
        "and Industry in Hyde Park has the U-505 Submarine, a World War II U-boat, and Science "
        "Storms, where kids can step into a tornado. Print the hunt below and tick off the U-505, "
        "Science Storms, the Henry Crown Space Center and The Great Train Story."
    ),
}
PAGE_COPY["/field-pack/national-aquarium-baltimore/"] = {
    "h1": "Washington DC Aquarium Scavenger Hunt: National Aquarium, Baltimore",
    "intro": (
        "Looking for an aquarium scavenger hunt near Washington DC? The National Aquarium is not "
        "in DC: it is in Baltimore, on the Inner Harbor, 38 miles from DC (about an hour by car). "
        "Print the hunt below and look for Atlantic puffins, a two-toed sloth in the rain forest, "
        "Jellies Invasion and Shark Alley."
    ),
}
PAGE_COPY["/field-pack/aquarium-of-the-pacific/"] = {
    "h1": "Los Angeles Area Aquarium Scavenger Hunt: Aquarium of the Pacific, Long Beach",
    "intro": (
        "Looking for an aquarium scavenger hunt in Los Angeles? The Aquarium of the Pacific is in "
        "Long Beach, in Los Angeles County. Print the hunt below and look for southern sea otters, "
        "tufted puffins, Shark Lagoon and the jellies."
    ),
}
PAGE_COPY["/field-pack/amnh/"] = {
    "h1": "AMNH Scavenger Hunt: American Museum of Natural History",
    "intro": (
        "Looking for an AMNH scavenger hunt? The American Museum of Natural History in New York "
        "has Tyrannosaurus rex in the Hall of Saurischian Dinosaurs, a 94-foot, 21,000-pound blue "
        "whale model in the Milstein Hall of Ocean Life, and the Rose Center for Earth and Space. "
        "Print the hunt below and tick off the T. rex, the blue whale, the Akeley Hall elephants "
        "and the Rose Center."
    ),
}
PAGE_COPY["/field-pack/california-science-center/"] = {
    "h1": "Los Angeles Science Museum Scavenger Hunt: California Science Center",
    "intro": (
        "Looking for a science museum scavenger hunt in Los Angeles? The California Science "
        "Center in Exposition Park is home to Space Shuttle Endeavour, standing in launch "
        "position in the Samuel Oschin Shuttle Gallery. Print the hunt below and tick off "
        "Endeavour, the rockets, the hands-on labs and the ecosystems galleries."
    ),
}

PAGE_COPY["/field-pack/st-louis-zoo/"] = {
    "h1": "St. Louis Zoo Scavenger Hunt",
    "intro": (
        "Looking for a St. Louis Zoo scavenger hunt? The Saint Louis Zoo in Forest Park has "
        "western lowland gorillas, chimpanzees and Sumatran orangutans in Jungle of the Apes, "
        "and reticulated giraffes. Print the hunt below and tick off the apes, a giraffe and "
        "the other stops."
    ),
}
PAGE_COPY["/field-pack/lincoln-park-zoo/"] = {
    "h1": "Lincoln Park Zoo Scavenger Hunt",
    "intro": (
        "Looking for a Lincoln Park Zoo scavenger hunt? Lincoln Park Zoo in Chicago has "
        "western lowland gorillas and chimpanzees at the Regenstein Center for African Apes, "
        "African penguins at Pritzker Penguin Cove, and African lions at the Pepper Family "
        "Wildlife Center. Print the hunt below and tick off the apes, the penguins and the lions."
    ),
}
PAGE_COPY["/field-pack/arizona-science-center/"] = {
    "h1": "Phoenix Science Museum Scavenger Hunt: Arizona Science Center",
    "intro": (
        "Looking for a science museum scavenger hunt in Phoenix? Arizona Science Center in "
        "downtown Phoenix has four levels of hands-on exhibits, the Dorrance DOME and the CREATE "
        "makerspace. Print the hunt below and tick off All About Me, Flight Zone, the Evans Family "
        "SkyCycle and CaveScape as kids find them."
    ),
}
PAGE_COPY["/field-pack/museum-of-science-boston/"] = {
    "h1": "Boston Science Museum Scavenger Hunt: Museum of Science",
}
