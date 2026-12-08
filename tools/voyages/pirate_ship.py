"""Pirate voyage: the script. tools/build_voyage.py turns this into clips and voyage.json.

Lines are "N: ..." (narrator) or "S: ..." (sidekick); " | " joins two speakers into one clip.
Square brackets are acting directions for the voice, never spoken. Every list is a set of
variations; one is picked at random each time.

Rules for the words: for children of 3 and 5. Short sentences. Nothing scary, no monsters,
no fighting, nobody gets hurt, nobody loses. Say what a sound is ("the sails flap") instead of
spelling the noise; the one exception is that pirates may say "Arrr" and "Ahoy". The cannon
only ever fires harmless things (bubbles, coconuts into the sea, confetti). Each intro must
tell the crew exactly what to do with the buttons for its kind:
  follow    the narrator calls stations one by one; press the one that blinks
  pump      one button blinks fast; press it lots of times
  chase     a light hops from button to button; press it before it moves
  echo      watch the lights, then press them in the same order
  freeze    hands off until the lights come on, then press
  together  two buttons blink; press both at the same time
  choose    two buttons light in turn, one for each way to go; press the one you want
  hold      one button blinks; press it and keep it down until told to let go
"""

THEME = {
    "id": "pirate-ship",
    "name": "Pirate ship",
    "icon": "🏴‍☠️",
    "title": "Pirate voyage",
    "voices": {
        "N": {"voice": "Hardscrabble", "style": "[Jolly, hearty pirate captain, warm and kind, big smile]"},
        "S": {"voice": "Callum", "style": "[Squawky, high, funny parrot voice, quick]"},
    },
    "music": [
        "Jolly instrumental sea shanty for young children, accordion, fiddle and tin whistle, "
        "bouncy and cheerful, warm and friendly, no vocals, steady throughout",
    ],
    "ambience": ("On the deck of a wooden sailing ship at sea, gentle waves lapping on the hull, "
                 "creaking timbers, light wind in the rigging, cinematic film sound design, steady and calm", 20),
    "sfx": {
        "win": ("Cinematic success sting, warm orchestral swell with bright fiddle and shimmering chimes, "
                "short and triumphant", 2.5),
        "treasure": ("Cinematic treasure discovery, a heavy wooden chest lid creaking open into a bright golden "
                     "shimmering chord, film sound design", 3.5),
        "visitor": ("Soft cinematic splash beside a wooden ship followed by two gentle warm chime tones, friendly", 1.5),
        "launch": ("Cinematic sailing ship setting sail, heavy anchor chain winding up, big canvas sails unfurling "
                   "and filling with wind, the ship surging forward through the waves, rich and powerful, "
                   "high fidelity film sound design", 7),
        "arrive": ("Cinematic wooden sailing ship gliding into a calm harbour, water rippling softly along the hull, "
                   "sails easing, distant gulls, smooth and peaceful", 4),
    },
    "select": "N: Pirate ship! Ahoy, shipmates.",
    "stations": [
        {"name": "Cannon", "call": ["N: Cannon!", "N: Fire the bubble cannon!"],
         "sfx": [("Cinematic ship's cannon firing, deep rounded boom with a rush of air and a spray of fizzing bubbles, "
                  "warm and powerful, film sound design", 2.5),
                 ("Deep cinematic cannon thump rolling across open water, followed by a big distant splash, "
                  "rich and full, high fidelity", 2.5)]},
        {"name": "Sails", "call": ["N: Sails!", "N: Raise the sails!"],
         "sfx": [("Cinematic large canvas sail unfurling and snapping full of wind, ropes running through wooden "
                  "pulleys, film sound design", 2.5),
                 ("Heavy sailcloth billowing in a strong fresh gust, rigging creaking under the strain, "
                  "cinematic, high fidelity", 2.0)]},
        {"name": "Anchor", "call": ["N: Anchor!", "N: Wind the anchor!"],
         "sfx": [("Cinematic heavy iron anchor chain rattling through a wooden ship's hull, deep and weighty, "
                  "film sound design", 2.5),
                 ("Large iron anchor plunging into the sea with a deep heavy splash and a rush of bubbles, "
                  "cinematic, high fidelity", 2.5)]},
        {"name": "Spyglass", "call": ["N: Spyglass!", "N: Look through the spyglass!"],
         "sfx": [("Brass telescope sliding open in smooth metallic clicks, finishing with a soft bright glint chime, "
                  "cinematic film sound design", 2.0),
                 ("Polished brass spyglass extending with a clean metal slide, then a gentle shimmering tone of "
                  "discovery, high fidelity", 2.0)]},
        {"name": "Parrot", "call": ["N: Parrot!", "N: Call Pickles the parrot!"],
         "sfx": [("A real tropical parrot giving two bright cheerful squawks, close and clear, natural recording, "
                  "cinematic sound design", 2.0),
                 ("Parrot wings fluttering past close by, then a happy chattering parrot call, realistic, "
                  "high fidelity", 2.0)]},
        {"name": "Ship's bell", "call": ["N: Ship's bell!", "N: Ring the ship's bell!"],
         "sfx": [("Cinematic brass ship's bell struck twice, clear warm ring with a long resonant tail, "
                  "film sound design", 2.5),
                 ("Large brass ship's bell ringing three bright strikes over open water, rich and resonant, "
                  "high fidelity", 3.0)]},
    ],
    "say": {
        "rollcall": [
            "N: Ahoy, shipmates! Welcome aboard. Press your blinking button to join my crew.",
            "N: All hands on deck! Find a blinking button and press it to come sailing.",
            "N: The sea is sparkling today. Who is sailing with me? Press your blinking button.",
        ],
        "rollcall_done": [
            "N: Arrr! What a fine crew.",
            "S: Crew counted! Everybody is here! Crackers for all!",
            "N: Thank you, shipmates. Every pirate is ready.",
        ],
        # Said after roll call, by how many buttons joined, so everyone can check the count.
        "crew_1": ["N: I count one pirate aboard."],
        "crew_2": ["N: I count two pirates aboard."],
        "crew_3": ["N: I count three pirates aboard."],
        "crew_4": ["N: I count four pirates aboard."],
        "crew_5": ["N: I count five pirates aboard."],
        "crew_6": ["N: I count six pirates aboard."],
        "launch": [
            "N: Pull up the anchor. Let the sails fly. Off we go! | S: Bye bye, beach!",
            "N: Hold on to your hats, crew. The wind is in our sails, and the wide blue sea is waiting.",
            "N: Anchor up. Sails full. Goodbye, harbour. Hello, sea!",
        ],
        "travel": [
            "N: Onward, over the bright blue sea.",
            "N: Well done, crew. Let's sail on and see what we find.",
            "S: Next stop, somewhere new! I hope they have crackers.",
            "N: The ship rolls gently on, past sunny islands and splashing waves.",
        ],
        "praise": [
            "S: You did it! Clever pirates!",
            "S: Wow! Best crew on the sea!",
            "N: Arrr! Fine work, shipmates.",
            "S: Hooray! A cracker for everybody!",
        ],
        "nudge": [
            "S: Look for the blinking light!",
            "N: Find the button that is blinking, shipmate, and press it.",
            "S: It's blinking! Can you see it?",
        ],
        "help": [
            "S: I'll get that one. There! All done.",
            "N: That was a tricky one. Pickles, lend a wing, please. | S: Got it!",
            "S: Let me peck that one for you. Teamwork!",
        ],
        "oops": [
            "S: Not yet! Hands up high. Wait for the lights.",
            "N: Steady now, shipmates. Hands off the buttons until the lights come on.",
            "S: Oops, too soon! Wait, wait, wait.",
        ],
        "go": [
            "N: Now! Press the blinking lights!",
            "S: Go, go, go!",
            "N: Lights are on. Press now, crew!",
        ],
        "watch": [
            "N: Watch the lights carefully, shipmates.",
            "S: Eyes on the lights! Here it comes.",
        ],
        "your_turn": [
            "N: Your turn. Press the same lights.",
            "S: Now you! Same order!",
        ],
        "again": [
            "N: Nearly, shipmates. Let's watch one more time.",
            "S: So close! Look again.",
        ],
        "hello": [
            "S: Press any button to say ahoy!",
            "N: Let's say ahoy. Press a blinking button.",
            "S: Wave with a button! Any button!",
        ],
        "treasure": [
            "N: Wait. Something is bobbing in the waves. Let's scoop it up.",
            "S: Ooh! Something shiny! Bring it aboard!",
            "N: Shipmates, we have found a treasure for our chest.",
        ],
        "ending_great": [
            "N: We are home, safe in the harbour. That was a perfect voyage. You are the finest pirates on the sea. | S: Hooray for the crew!",
            "N: Anchor down. Every rope and sail worked perfectly. I am so proud of this crew.",
        ],
        "ending_good": [
            "N: We are home, safe in the harbour. What a grand voyage. Thank you, shipmates. | S: Let's sail again soon!",
            "N: Anchor down. Well sailed, everybody. The sea will be waiting for next time.",
        ],
        "ending_wobbly": [
            "N: We are home. That was a wobbly, splashy voyage, and we made it together. | S: I love wobbly voyages!",
            "N: Anchor down. A bumpy trip, and a happy one. Thank you, shipmates.",
        ],
        "hold_on": [
            "N: Keep holding, shipmate. Don't let go yet.",
            "S: Hold it! Hold it! Press it down again and keep it there!",
        ],
        "let_go": [
            "N: And, let go. Well held, shipmate.",
            "S: Let go! Let go! You did it!",
        ],
        "cancel": [
            "N: Voyage paused. Sailing home now. See you next time, shipmates.",
            "S: Okay! Parking the pirate ship. Bye for now!",
        ],
    },
    "encounters": [
        {"id": "rope-hold", "name": "Hold the rope", "kind": "hold", "seconds": 4,
         "sfx": ("A big canvas sail being hauled up a wooden mast, rope running through creaking pulleys, cinematic film sound design", 3),
         "loop": ("A thick ship's rope pulled tight and held, slow steady creak of rope and timber, cinematic", 5),
         "intro": ["N: The big sail is going up, and I need a strong pirate to hold the rope. One button is blinking. Press it, and keep it pressed down. Don't let go until I say.",
                   "S: Hold the rope! Press the blinking button and keep holding! Don't let go!"],
         "win": ["N: The sail is up and tied tight. Strong work.", "S: Strong pirate! Strong pirate!"]},
        {"id": "spyglass-hold", "name": "Hold the spyglass still", "kind": "hold", "seconds": 5,
         "sfx": ("A brass telescope sliding open section by section with soft metallic clicks, cinematic", 2.5),
         "loop": ("Calm open sea breeze with a soft steady shimmering tone of anticipation, gentle, cinematic", 5),
         "intro": ["N: I think I see an island, far away. Press the blinking button and hold it down to keep my spyglass very still. Don't let go until I say.",
                   "N: Something is out there on the sea. Hold the blinking button down, nice and steady, so I can look."],
         "win": ["N: There it is. An island with one tall palm tree. Well spotted.", "S: Land ho! Pickles saw it first!"]},
        {"id": "islands", "name": "Little islands", "kind": "follow", "steps": 4,
         "sfx": ("Cinematic wooden sailing ship gliding between small islands, waves washing softly onto sand, "
                 "palm leaves rustling in a warm breeze, film sound design", 4),
         "intro": ["N: Lots of little sandy islands, all around us. I will call a station. Press the button that blinks to steer us between them.",
                   "N: Islands ahead, crew. Listen for your station, and press the blinking button to sail around each one."],
         "win": ["N: We sailed around every island. Smooth steering, shipmates.", "N: All clear. We did not even tickle the sand."]},
        {"id": "dolphins", "name": "Dolphin splash", "kind": "chase", "catches": 3,
         "sfx": ("A pod of dolphins leaping beside a sailing ship, bright splashes and happy dolphin clicks and whistles, "
                 "cinematic, high fidelity", 3.5),
         "loop": ("A single dolphin leaping and landing with a bright clean splash, cinematic", 1.2),
         "intro": ["N: Dolphins! They are jumping all around the ship. A light will hop from button to button. Press it quickly to splash hello to a dolphin.",
                   "S: Dolphins! Dolphins! The light hops from button to button. Press it fast, before it hops away!"],
         "win": ["N: The dolphins are spinning in the air. They love their new friends.", "S: Splash! I am all wet! I love it!"]},
        {"id": "jam-deck", "name": "Sticky deck", "kind": "pump", "presses": 8,
         "sfx": ("A glass jar tipping over and rolling across a wooden ship's deck, soft sticky splat, "
                 "realistic film sound design", 3),
         "loop": ("Stiff brush scrubbing wet wooden planks with soapy water, two quick strokes, crisp and realistic", 1.2),
         "intro": ["N: Oh, Pickles. You spilled jam all over the deck. One button is blinking fast. Press it again and again to scrub the deck clean.",
                   "S: Oops! I dropped my jam cracker! Scrub, scrub, scrub! Press the fast blinking button, lots of times!"],
         "win": ["N: The deck is shining. I can see my beard in it.", "S: All clean! Can I have more jam now?"]},
        {"id": "lighthouse", "name": "Lighthouse hello", "kind": "echo",
         "sfx": ("A tall lighthouse on a rocky point, slow deep rotating lamp hum, waves below and a warm distant "
                 "harbour horn, cinematic", 3.5),
         "intro": ["N: The lighthouse is flashing a hello to us. Watch which buttons light up, then press them in the same order.",
                   "N: A message in lights, from the lighthouse keeper. Watch closely, then press the same lights in the same order."],
         "win": ["N: The lighthouse keeper is waving her hat. She says, ahoy, friends.", "N: Perfect copy. The big lamp is winking back at us."]},
        {"id": "sleepy-whale", "name": "Sleepy whale", "kind": "freeze",
         "sfx": ("A large whale breathing slowly at the surface of a calm sea, soft deep whale song far below, "
                 "peaceful and quiet, cinematic", 4),
         "intro": ["N: Shh. A baby whale is fast asleep, right beside the ship. Hands off the buttons. Wait very quietly, until the lights come on.",
                   "S: [whispering] Shh. The little whale is sleeping. Don't touch the buttons until they light up."],
         "win": ["N: We drifted past. The little whale is still dreaming.", "N: Not a splash. Sweet dreams, little whale."]},
        {"id": "big-wheel", "name": "The big wheel", "kind": "together",
         "sfx": ("A large wooden ship's wheel turning with heavy creaks, rudder ropes straining and the hull leaning "
                 "into a turn, cinematic", 3.5),
         "intro": ["N: The ship's wheel is very big and very heavy. It takes two pirates to turn it. Two buttons are blinking. Press them both at the very same time.",
                   "N: Time to turn the ship, and the wheel needs teamwork. Two blinking buttons. Press both together. Ready?"],
         "win": ["N: Round she goes. A perfect turn.", "S: We turned the whole ship! Strong pirates!"]},
        {"id": "fork", "name": "Which way?", "kind": "choose",
         "sfx": ("A brass compass needle swinging and settling, then two soft warm bell tones like a gentle question, "
                 "cinematic", 2),
         "intro": ["N: I can see two places on my map. You choose, shipmates.",
                   "N: Two ways across the sea. Which way shall we sail?"],
         "options": [
             {"say": ["N: This button sails us to Coconut Island."],
              "picked": ["N: To Coconut Island we go."], "next": "coconut-island"},
             {"say": ["N: And this button sails us to the Rainbow Reef."],
              "picked": ["N: Setting sail for the Rainbow Reef."], "next": "rainbow-reef"},
         ]},
        {"id": "coconut-island", "name": "Coconut Island", "kind": "pump", "presses": 7, "only_after_choice": True,
         "sfx": ("A rowing boat sliding up onto a sandy tropical beach, gentle surf, palm trees swaying and "
                 "tropical birds calling, cinematic", 4),
         "loop": ("A palm tree shaken once, leaves rustling, then a coconut landing in soft sand with a deep thud, "
                  "realistic", 1.3),
         "intro": ["N: Here is Coconut Island, and the palm tree is full of coconuts. One button is blinking fast. Press it again and again to shake the tree."],
         "win": ["N: Coconuts for everyone. One each, and one for the cannon to plop into the sea.", "S: Coconut! It is bigger than me!"]},
        {"id": "rainbow-reef", "name": "Rainbow Reef", "kind": "chase", "catches": 3, "only_after_choice": True,
         "sfx": ("Underwater on a bright coral reef, soft bubbling currents and shimmering glassy tones, calm and "
                 "full of wonder, cinematic", 4),
         "loop": ("A quick underwater swish of a small fish darting by, with a bright bubbly chime, cinematic", 1.2),
         "intro": ["N: The water here is full of little rainbow fish. A light will hop from button to button. Press it quickly each time to tickle a fish."],
         "win": ["N: The rainbow fish are dancing in circles. What a sight.", "S: Red fish! Blue fish! Spotty fish! So many!"]},
        {"id": "cookie-pirates", "name": "The cookie pirates", "kind": "pump", "presses": 8,
         "sfx": ("A second wooden sailing ship drawing alongside, sails flapping, and a merry crew of sailors "
                 "shouting a big friendly Arrr across the water, cinematic", 4),
         "loop": ("A soft deep cannon thump releasing a rush of fizzing, popping soap bubbles, warm and airy, cinematic", 1.5),
         "intro": ["N: Here come the silly pirates of the Wobbly Duck. They say, Arrr, we want your cookies! Let's send them bubbles instead. One button is blinking fast. Press it again and again to fire the bubble cannon.",
                   "S: The silly pirates want our cookies! Bubble time! Press the fast blinking button, lots and lots of times!"],
         "win": ["N: They are popping bubbles and dancing on their deck. We will share our cookies after all.",
                 "S: Bubbles on their hats! They love it!"]},
        {"id": "turtle-crossing", "name": "Turtle crossing", "kind": "follow", "steps": 4,
         "sfx": ("Sea turtles surfacing one after another in calm water, soft breaths and gentle flipper splashes, "
                 "peaceful, cinematic", 3.5),
         "intro": ["N: Slow down, crew. A family of sea turtles is crossing in front of us. I will call a station. Press the button that blinks, and we will sail gently around them.",
                   "N: Sea turtles ahead. Listen for your station, and press its blinking button to steer around them."],
         "win": ["N: Every turtle is safely across. The littlest one waved a flipper.", "N: Off they paddle. Thank you for waiting, shipmates."]},
        {"id": "hat-chase", "name": "The Captain's hat", "kind": "chase", "catches": 4,
         "sfx": ("A sudden strong gust of sea wind sweeping across a ship's deck, sails rippling and ropes humming, "
                 "cinematic", 3),
         "loop": ("A quick swirl of wind whipping past, ending in a soft cloth flutter, cinematic", 1.2),
         "intro": ["N: Oh no, my hat! The wind has blown it right off my head. A light will hop from button to button. Press it quickly to catch my hat.",
                   "S: The Captain's hat is flying! Catch the light before it hops away!"],
         "win": ["N: Got it. My hat is back on my head, where it belongs.", "S: Nice catch! The hat landed on me first!"]},
        {"id": "octopus-dance", "name": "Octopus dance", "kind": "echo",
         "sfx": ("A large octopus rising gently beside a wooden ship, soft water swirling, bubbles and a playful "
                 "low marimba-like ripple, cinematic", 3),
         "intro": ["N: A friendly octopus is doing a dance for us, with all eight arms. Watch which buttons light up, then press them in the same order to dance back.",
                   "S: The octopus wants to dance! Watch the lights, then press the same ones in the same order!"],
         "win": ["N: The octopus is clapping, with all eight arms. That is a lot of clapping.", "S: I can dance too! Look at my wings!"]},
        {"id": "butterfly", "name": "Butterfly on board", "kind": "freeze",
         "sfx": ("Very quiet calm sea, a faint warm breeze and tiny delicate fluttering wings close by, soft gentle "
                 "harp shimmer, cinematic", 4),
         "intro": ["N: Shh. A little blue butterfly has landed on my nose. Nobody move. Hands off the buttons, and wait for the lights to come on.",
                   "S: [whispering] A butterfly! On the Captain's nose! Hands in the air. Don't press until the lights come on."],
         "win": ["N: Off it flutters, over the sea. Well waited, shipmates.", "N: It tickled, and I did not sneeze. Thank you for being so still."]},
        {"id": "floating-chest", "name": "The heavy lid", "kind": "together",
         "sfx": ("A big wooden chest hauled dripping onto a ship's deck, water pouring off, heavy iron hinges and a "
                 "solid thud, cinematic", 3.5),
         "intro": ["N: We pulled a big wooden chest out of the sea, and the lid is far too heavy for one pirate. Two buttons are blinking. Press both at the same time to lift it.",
                   "S: A chest! What's inside? Two buttons, same time, to lift the lid!"],
         "win": ["N: It is open. And it is full, right to the top, with bananas.", "S: Rubber ducks! Hundreds of rubber ducks! Best chest ever!"]},
        # Finales: one of these ends every voyage.
        {"id": "full-sail", "name": "Full sail for home", "kind": "pump", "presses": 10, "finale": True,
         "sfx": ("Cinematic strong fair wind rising at sea, rigging humming and a great ship beginning to gather speed, "
                 "building and powerful", 5),
         "loop": ("A crew hauling a thick rope through a wooden pulley, then heavy canvas snapping tight in the wind, "
                  "cinematic", 1.5),
         "intro": ["N: Time to sail home, and we need our biggest sail, right at the very top. One button is blinking fast. Press it as many times as you can to pull the rope.",
                   "N: Home is far across the sea, so we need every bit of wind. Pull the rope, crew. Press the fast blinking button, again and again."],
         "win": ["N: Up she goes! The big sail is full, the ship is flying over the waves, and there is our harbour.",
                 "N: We are racing the seagulls. I can see home."]},
        {"id": "harbour-party", "name": "Harbour party", "kind": "follow", "steps": 5, "finale": True,
         "sfx": ("A lively harbour town welcoming a ship, a happy crowd cheering on the quay, flags flapping and "
                 "bright bells ringing, warm and festive, cinematic", 4),
         "intro": ["N: Our last stop is the harbour, and the whole town has come out to see us. Let's put on a show. I will call a station. Press the button that blinks.",
                   "N: The harbour is having a party for us, and they want to see what our ship can do. Listen for your station, and press the blinking button."],
         "win": ["N: They are cheering and throwing their hats in the air. What a show.",
                 "N: One last puff of confetti from the cannon. The whole town is clapping. Time to drop the anchor."]},
        {"id": "glowing-sea", "name": "The glowing sea", "kind": "chase", "catches": 5, "hops": 12, "finale": True,
         "sfx": ("A calm sea at night glowing with soft light, gentle waves, a majestic airy shimmer and deep quiet "
                 "wonder, cinematic", 5),
         "loop": ("A soft magical sparkle rising from water, warm glassy chime with a glowing tail, cinematic", 1.2),
         "intro": ["N: The sun has gone down, and the sea is glowing with tiny sparkles. A light will hop from button to button. Each time you press it, we catch a sparkle to light our way home.",
                   "N: Look, shipmates. The water is twinkling like the stars. Catch the hopping light, button by button, and the sparkles will show us the way home."],
         "win": ["N: Our ship is glowing from top to bottom. Now, home we go.", "S: I am a sparkly parrot! Best day ever!"]},
    ],
    "visitors": [
        {"id": "smiley-shark", "name": "Smiley shark", "line": "N: A friendly shark is swimming beside us. Look at that big smile. He has just brushed his teeth."},
        {"id": "old-turtle", "name": "Old sea turtle", "line": "N: A very old, very slow sea turtle is paddling past. She has a tiny crab riding on her shell."},
        {"id": "whale-fountain", "name": "Whale fountain", "line": "N: Look. A great big whale is blowing a fountain of water, high into the sky."},
        {"id": "seal", "name": "Clapping seal", "line": "S: A seal! It is clapping its flippers! Is it clapping for me?"},
        {"id": "pelican", "name": "Postman pelican", "line": "N: A pelican is flying by with a letter in its beak. The post has arrived."},
        {"id": "penguin", "name": "Holiday penguin", "line": "N: Oh. A penguin on a little raft, wearing sunglasses. I think he is on holiday."},
        {"id": "duck-family", "name": "Duck family", "line": "N: A mother duck and five little ducklings are paddling past, all in a row."},
        {"id": "dancing-crab", "name": "Dancing crab", "line": "S: A crab on the deck! It is dancing sideways! Dance, crab, dance!"},
        {"id": "jellyfish", "name": "Lantern jellyfish", "line": "N: Pink jellyfish are drifting by. They glow like little lanterns."},
        {"id": "rowing-cat", "name": "Rowing cat", "line": "N: There is a cat in a tiny rowing boat. She is fishing, with a very small fishing rod."},
    ],
    "treasures": [
        {"id": "gold-coin", "name": "Gold coin", "icon": "🪙", "line": "N: It is a big gold coin. It shines like the sun."},
        {"id": "treasure-map", "name": "Treasure map", "icon": "🗺️", "line": "N: It is a treasure map, with a big red cross. One day we will follow it."},
        {"id": "pearl", "name": "Pearl", "icon": "🦪", "line": "N: It is a round white pearl, as smooth as a marble."},
        {"id": "singing-shell", "name": "Singing shell", "icon": "🐚", "line": "N: It is a seashell. Hold it to your ear, and you can hear the sea."},
        {"id": "bottle-letter", "name": "Letter in a bottle", "icon": "📜", "line": "N: It is a letter in a bottle. It says, hello from the other side of the sea."},
        {"id": "compass", "name": "Golden compass", "icon": "🧭", "line": "N: It is a golden compass. The little arrow always points the way home."},
        {"id": "golden-key", "name": "Golden key", "icon": "🔑", "line": "N: It is a tiny golden key. I wonder what it opens."},
        {"id": "coconut-cup", "name": "Coconut cup", "icon": "🥥", "line": "N: It is a cup made from a coconut. Perfect for pirate juice."},
        {"id": "cracker-tin", "name": "Tin of crackers", "icon": "🍘", "line": "S: It's a tin of crackers! A whole tin! This is the best treasure ever!"},
        {"id": "starfish", "name": "Starfish", "icon": "🌟", "line": "N: It is an orange starfish. It waved one arm, so we will pop it back in the sea later."},
        {"id": "pirate-crown", "name": "Sea crown", "icon": "👑", "line": "N: It is a crown made of shells and gold. Who will wear it first?"},
        {"id": "little-anchor", "name": "Little anchor", "icon": "⚓", "line": "N: It is a tiny silver anchor, small enough to keep in your pocket."},
        {"id": "sea-gem", "name": "Sea gem", "icon": "💎", "line": "N: It is a blue gem, the very same colour as the sea."},
        {"id": "parrot-feather", "name": "Rainbow feather", "icon": "🪶", "line": "S: It's a rainbow feather! It is not mine. Mine are all still on!"},
        {"id": "rubber-duck", "name": "Pirate duck", "icon": "🦆", "line": "N: It is a rubber duck, wearing a tiny pirate hat. Ahoy, little duck."},
        {"id": "crew-flag", "name": "Crew flag", "icon": "🚩", "line": "N: It is a little flag for our ship. It says, best crew on the sea."},
    ],
}
