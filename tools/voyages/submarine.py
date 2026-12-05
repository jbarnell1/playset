"""Deep sea voyage: the script. tools/build_voyage.py turns this into clips and voyage.json.

Lines are "N: ..." (narrator) or "S: ..." (sidekick); " | " joins two speakers into one clip.
Square brackets are acting directions for the voice, never spoken. Every list is a set of
variations; one is picked at random each time.

Rules for the words: for children of 3 and 5. Short sentences. Nothing scary, no monsters,
nobody gets hurt, nobody loses. Say what a sound is ("the propeller hums") instead of spelling
the noise. Each intro must tell the crew exactly what to do with the buttons for its kind:
  follow    the narrator calls stations one by one; press the one that blinks
  pump      one button blinks fast; press it lots of times
  chase     a light hops from button to button; press it before it moves
  echo      watch the lights, then press them in the same order
  freeze    hands off until the lights come on, then press
  together  two buttons blink; press both at the same time
  choose    two buttons light in turn, one for each way to go; press the one you want
"""

THEME = {
    "id": "submarine",
    "name": "Submarine",
    "icon": "🐠",
    "title": "Deep sea voyage",
    "voices": {
        "N": {"voice": "George", "style": "[Calm, kind submarine commander, gentle smile, full of quiet wonder]"},
        "S": {"voice": "Jessica", "style": "[Bright, bubbly, friendly young dolphin character, quick and warm]"},
    },
    "music": [
        "Calm dreamy underwater music for young children, soft vibraphone, gentle ukulele, warm floating pads, "
        "peaceful and happy, cinematic and spacious, steady throughout",
    ],
    "ambience": ("Inside a submarine deep underwater, soft low hum, slow muffled water movement against the hull, "
                 "occasional distant bubbles, cinematic film sound design, calm and steady", 20),
    "sfx": {
        "win": ("Cinematic success sting, warm orchestral swell with shimmering chimes and a soft rush of bubbles, "
                "short and triumphant", 2.5),
        "treasure": ("Cinematic magical discovery underwater, glowing shimmer rising into a bright sparkling chord, "
                     "film sound design", 3.5),
        "visitor": ("Soft cinematic underwater chime, two gentle glassy tones with a light ripple of bubbles, friendly", 1.5),
        "launch": ("Cinematic submarine dive, a heavy steel hatch closing with a solid thud, ballast tanks flooding, "
                   "then the submarine sinking under the waves in a great rush of bubbles, high fidelity film sound design", 7),
        "arrive": ("Cinematic submarine rising and breaking the ocean surface with a great wash of water, "
                   "waves settling into calm open air, high fidelity", 4),
    },
    "select": "N: Submarine! Ready to dive.",
    "stations": [
        {"name": "Dive tanks", "call": ["N: Dive tanks!", "N: Fill the dive tanks!"],
         "sfx": [("Cinematic submarine ballast tanks flooding, deep rush of water and a great burst of rolling bubbles, "
                  "film sound design", 2.5),
                 ("Submarine dive tanks venting, powerful smooth hiss of air and deep underwater bubbles, high fidelity", 2.0)]},
        {"name": "Sonar", "call": ["N: Sonar!", "N: Send a sonar ping!"],
         "sfx": [("Cinematic submarine sonar ping, one clear resonant tone with a long soft underwater echo, "
                  "film sound design", 2.5),
                 ("Two gentle sonar pings fading away into deep water, clean and glassy, cinematic", 2.5)]},
        {"name": "Propeller", "call": ["N: Propeller!", "N: Spin the propeller!"],
         "sfx": [("Cinematic submarine propeller spinning up, deep smooth underwater churning with a warm bass thrum, "
                  "film sound design", 2.5),
                 ("Large ship propeller surging through deep water, powerful rushing swirl, high fidelity", 2.0)]},
        {"name": "Searchlight", "call": ["N: Searchlight!", "N: Shine the searchlight!"],
         "sfx": [("Large searchlight switching on, a solid heavy switch then a warm electric hum swelling to full power, "
                  "cinematic film sound design", 2.0),
                 ("Powerful lamp powering up underwater, deep click and a bright rising shimmer, high fidelity", 2.0)]},
        {"name": "Whale song", "call": ["N: Whale song!", "N: Sing to the whales!"],
         "sfx": [("Realistic humpback whale song, one long gentle rising call echoing through the deep ocean, "
                  "cinematic and peaceful", 3.5),
                 ("Two soft whale calls answering each other far away underwater, warm and majestic, high fidelity", 3.0)]},
        {"name": "Dive horn", "call": ["N: Dive horn!", "N: Sound the big dive horn!"],
         "sfx": [("Deep majestic submarine horn, one long warm low note resonating through the water, "
                  "cinematic film sound design", 3.0),
                 ("Great ship horn heard underwater, two rich deep notes with a rolling echo, grand and calm, high fidelity", 3.0)]},
    ],
    "say": {
        "rollcall": [
            "N: Good morning, crew. Welcome aboard. Press your blinking button to take your station.",
            "N: All crew to the submarine, please. Find a blinking button and press it to join the voyage.",
            "N: The sea is calm and blue today. Who is diving with me? Press your blinking button.",
        ],
        "rollcall_done": [
            "N: All stations ready. What a fine crew.",
            "S: Everybody is here! I counted with my flippers!",
            "N: Thank you, crew. Every station is ready to dive.",
        ],
        "launch": [
            "N: Hatch closed. Three. Two. One. Dive! | S: Down we go!",
            "N: Hold on, crew. We are going down, down, under the waves, into the deep blue sea.",
            "N: Tanks filling. Goodbye, sunshine. Hello, fishes.",
        ],
        "travel": [
            "N: Onward, through the deep blue.",
            "N: Well done. Let's glide on and see what we find.",
            "S: Follow me! I know a good place!",
            "N: The submarine hums along, past waving seaweed and tiny silver fish.",
        ],
        "praise": [
            "S: You did it! Great diving!",
            "S: Wow! Best crew in the whole sea!",
            "N: Lovely work, crew.",
            "S: That was amazing! A flipper clap for everybody!",
        ],
        "nudge": [
            "S: Look for the blinking light!",
            "N: Find the button that is blinking, and press it.",
            "S: It's blinking! Can you see it?",
        ],
        "help": [
            "S: I'll nudge that one with my nose. There! All done.",
            "N: That was a tricky one. Splash, lend a flipper, please. | S: Got it!",
            "S: Let me get that one for you. Teamwork!",
        ],
        "oops": [
            "S: Not yet! Flippers up high. Wait for the lights.",
            "N: Gently now. Hands off the buttons until the lights come on.",
            "S: Oops, too soon! Wait, wait, wait.",
        ],
        "go": [
            "N: Now! Press the blinking lights!",
            "S: Go, go, go!",
            "N: Lights are on. Press now!",
        ],
        "watch": [
            "N: Watch the lights carefully.",
            "S: Eyes on the lights! Here it comes.",
        ],
        "your_turn": [
            "N: Your turn. Press the same lights.",
            "S: Now you! Same order!",
        ],
        "again": [
            "N: Nearly. Let's watch one more time.",
            "S: So close! Look again.",
        ],
        "hello": [
            "S: Press any button to say hello!",
            "N: Let's say hello. Press a blinking button.",
            "S: Wave with a button! Any button!",
        ],
        "treasure": [
            "N: Wait. The searchlight has found something shining in the sand.",
            "S: Ooh! Something shiny! I'll fetch it for you!",
            "N: Crew, we have found a treasure for our collection.",
        ],
        "ending_great": [
            "N: We are back in the sunshine, safe and sound. That was a perfect voyage. You are superstar divers. | S: Hooray for the crew!",
            "N: Up we come. Every station worked perfectly. I am so proud of this crew.",
        ],
        "ending_good": [
            "N: We are back in the sunshine, safe and sound. What a wonderful voyage. Thank you, crew. | S: Let's dive again soon!",
            "N: Up we come. Well dived, everybody. The fishes will be waiting for next time.",
        ],
        "ending_wobbly": [
            "N: We are home. That was a wobbly dive, and we made it together. | S: I love wobbly dives!",
            "N: Up we come. A splashy trip, and a happy one. Thank you, crew.",
        ],
        "cancel": [
            "N: Voyage paused. Floating back up now. See you next time, crew.",
            "S: Okay! Parking the submarine. Bye for now!",
        ],
    },
    "encounters": [
        {"id": "coral-garden", "name": "Coral garden", "kind": "follow", "steps": 4,
         "sfx": ("Gliding through a living coral reef underwater, soft crackling reef sounds and gentle swirling water, "
                 "cinematic film sound design", 4),
         "intro": ["N: A coral garden, pink and orange and gold. Let's steer gently through. I will call a station. Press the button that blinks.",
                   "N: Look at all the coral. Listen for your station, and press the blinking button to glide between the flowers of the sea."],
         "win": ["N: We drifted through without bending a single branch. Gentle steering.",
                 "N: Through the garden we went. The little fish came out to watch."]},
        {"id": "silver-fish", "name": "Silver fish", "kind": "chase", "catches": 3,
         "sfx": ("A huge school of small fish darting past underwater, fast shimmering rush of water, cinematic", 3),
         "loop": ("Quick bright underwater shimmer, a light glassy chime with tiny bubbles, cinematic", 1.2),
         "intro": ["N: A thousand silver fish are darting around us. Their light will hop from button to button. Press it quickly to swim along with them.",
                   "S: Silver fish! They want to play! Catch the light before it hops away!"],
         "win": ["N: We swam right in the middle of them. They flashed like little mirrors.",
                 "S: They let us join the fish dance! So shiny!"]},
        {"id": "bubble-party", "name": "Bubble party", "kind": "pump", "presses": 8,
         "sfx": ("A cluster of tiny sea creatures gathering underwater, soft playful water flutters and light bubbles, cinematic", 3),
         "loop": ("A stream of air bubbles bursting out underwater, round and fizzing, crisp high fidelity", 1.2),
         "intro": ["N: The seahorses are having a party, and they would love some bubbles. One button is blinking fast. Press it again and again to blow bubbles for them.",
                   "S: The seahorses want bubbles! Pump the fast blinking button, lots of times!"],
         "win": ["N: Bubbles everywhere. The seahorses are bobbing up and down in them.",
                 "S: Biggest bubble party ever! Thank you!"]},
        {"id": "lantern-fish", "name": "Lantern fish", "kind": "echo",
         "sfx": ("Soft glowing musical tones pulsing in deep calm water, gentle and magical, cinematic", 3),
         "intro": ["N: It is deep and quiet down here, and the little lantern fish are blinking a hello. Watch which buttons light up, then press them in the same order.",
                   "N: The lantern fish are talking in lights. Watch closely, then copy them."],
         "win": ["N: They understood us. Now they are all glowing at once.",
                 "N: Perfect copy. The lantern fish are lighting our way."]},
        {"id": "sleepy-clam", "name": "Sleepy giant clam", "kind": "freeze",
         "sfx": ("Very soft dreamy underwater lullaby tones with slow gentle bubbles, quiet and peaceful, cinematic", 4),
         "intro": ["N: Shh. A giant clam is fast asleep, with a pearl tucked in beside it. Hands off the buttons. Wait very quietly, until the lights come on.",
                   "S: [whispering] Shh. The big clam is sleeping. Don't touch the buttons until they light up."],
         "win": ["N: We floated past without a sound. The clam is still dreaming.",
                 "N: Not one ripple. Sleep well, giant clam."]},
        {"id": "shark-high-five", "name": "Shark high five", "kind": "together",
         "sfx": ("A large gentle sea creature gliding slowly past a submarine, deep smooth sweep of water, calm and friendly, cinematic", 3.5),
         "intro": ["N: A big friendly shark is smiling at us. She wants a high five, with both fins. Two buttons are blinking. Press them both at the very same time.",
                   "S: That's my friend the shark! Two blinking buttons, same time, for a double high five!"],
         "win": ["N: High five. She is swimming a happy circle around us.",
                 "S: Both fins! She says you are her new friends!"]},
        {"id": "fork", "name": "Which way?", "kind": "choose",
         "sfx": ("Soft cinematic underwater navigation chime, a gentle question in two glassy notes with a faint echo", 2),
         "intro": ["N: I can see two places to explore. You choose, crew.",
                   "N: Two paths along the sea floor. Which way shall we go?"],
         "options": [
             {"say": ["N: This button takes us to the old sunken ship."],
              "picked": ["N: To the sunken ship we go."], "next": "sunken-ship"},
             {"say": ["N: And this button takes us to the glowing crystal cave."],
              "picked": ["N: Setting course for the cave."], "next": "crystal-cave"},
         ]},
        {"id": "sunken-ship", "name": "Sunken ship", "kind": "pump", "presses": 7, "only_after_choice": True,
         "sfx": ("An old wooden shipwreck resting on the sea floor, slow deep timber creaks and soft drifting water, "
                 "peaceful and full of wonder, cinematic", 4),
         "loop": ("A short jet of water washing sand away underwater, soft sandy swirl, crisp high fidelity", 1.2),
         "intro": ["N: Here is an old ship, resting on the sand. Fish live in it now. And look, a treasure chest, all covered in sand. Press the fast blinking button again and again to wash the sand away."],
         "win": ["N: The chest is clean, and it is full of gold coins. A crab is guarding it proudly.",
                 "S: So much sparkle! The crab says we can look!"]},
        {"id": "crystal-cave", "name": "Crystal cave", "kind": "chase", "catches": 3, "only_after_choice": True,
         "sfx": ("Entering a vast underwater crystal cave, soft ringing glassy resonance and slow echoing drips, cinematic", 4),
         "loop": ("A single crystal chime ringing underwater, bright glassy ping with a long shimmer, cinematic", 1.2),
         "intro": ["N: The cave is full of crystals, and they glow when we come near. A light will hop from button to button. Press it each time to light up another crystal."],
         "win": ["N: The whole cave is glowing now, blue and green and purple.",
                 "S: It's like swimming inside a rainbow!"]},
        {"id": "sea-hill", "name": "Over the sea hill", "kind": "pump", "presses": 8,
         "sfx": ("A submarine slowing in front of a great underwater ridge, engine hum easing down, deep calm water, cinematic", 3),
         "loop": ("Submarine propeller giving a short strong push through water, deep surge, cinematic", 1.5),
         "intro": ["N: There is a tall hill on the sea floor, and we need a big push to climb over it. Press the fast blinking button lots of times to spin the propeller.",
                   "S: Up and over the hill! Pump the fast blinking button, again and again!"],
         "win": ["N: Over the top. And down the other side we glide.",
                 "S: We climbed a hill under the sea! I raced you to the top!"]},
        {"id": "baby-whale", "name": "Baby whale", "kind": "follow", "steps": 4,
         "sfx": ("A young whale calling softly underwater, short gentle high whale notes, sweet and curious, realistic and cinematic", 3),
         "intro": ["N: A baby whale is playing hide and seek with his mummy. Let's help him find her. I will call a station. Press the button that blinks.",
                   "N: This little whale would like some help finding his mum. Listen for your station, and press its blinking button."],
         "win": ["N: There she is. The baby whale is snuggled up beside his mummy.",
                 "N: We found her. They are singing a thank you song together."]},
        {"id": "jellyfish", "name": "Glowing jellyfish", "kind": "chase", "catches": 4,
         "sfx": ("Hundreds of glowing jellyfish drifting in deep water, soft airy shimmering tones rising and falling, cinematic", 4),
         "loop": ("Soft glowing pulse underwater, a warm bell-like tone with a gentle shimmer, cinematic", 1.2),
         "intro": ["N: Glowing jellyfish, floating all around us like little lamps. A light will hop from button to button. Press it to make a jellyfish glow.",
                   "S: Jellyfish lanterns! Catch the hopping light and watch them glow!"],
         "win": ["N: They are all glowing now. Pink, and blue, and gold.",
                 "N: The sea is full of soft lights. That was beautiful."]},
        {"id": "octopus-hello", "name": "Octopus hello", "kind": "echo",
         "sfx": ("A curious octopus moving gently over a submarine window, soft suction taps and little bubbles, friendly, cinematic", 3),
         "intro": ["N: An octopus is waving at us, one arm, then another, then another. Watch which buttons light up, then press the same ones to wave back.",
                   "N: The octopus is waving hello in lights. Watch, then copy her."],
         "win": ["N: She is waving all eight arms at once. I think she likes us.",
                 "S: She waved at me too! Hello, octopus!"]},
        {"id": "shy-seahorses", "name": "Shy seahorses", "kind": "freeze",
         "sfx": ("Tall seagrass swaying slowly underwater, very soft flowing water and faint delicate tones, quiet, cinematic", 4),
         "intro": ["N: Some shy little seahorses are peeping out of the seagrass. If we keep very still, they will come closer. Hands off the buttons, and wait for the lights.",
                   "N: Let's stop the propeller and float. Hands in the air. Wait for the lights before you press."],
         "win": ["N: They came right up to the window. One of them curled its tail at us.",
                 "N: So still, and so patient. The seahorses are not shy any more."]},
        {"id": "crab-door", "name": "The crab's front door", "kind": "together",
         "sfx": ("Two submarine robot arms extending underwater, smooth mechanical servo movement and a soft solid clunk, cinematic", 3),
         "intro": ["N: A round stone has rolled in front of a little crab's front door. Our two helper arms can roll it away. Press both blinking buttons together.",
                   "S: The crab can't get in to his house! Two buttons, same time, to move the stone!"],
         "win": ["N: The stone is out of the way. The crab is clicking his claws to say thank you.",
                 "S: He's home! He says come for tea!"]},
        # Finales: one of these ends every voyage.
        {"id": "sunshine-rise", "name": "Up to the sunshine", "kind": "pump", "presses": 10, "finale": True,
         "sfx": ("Cinematic submarine preparing to surface, deep building hum and pressure rising with great steady power", 5),
         "loop": ("Burst of air blowing water out of a submarine tank, strong rising rush of bubbles, cinematic", 1.5),
         "intro": ["N: Time to go home, up to the sunshine. We need to fill the tanks with air. Press the fast blinking button as many times as you can.",
                   "N: Home is up above us, where the sky is. Blow the tanks. Press the fast blinking button, again and again."],
         "win": ["N: Up, up, up. The water turns from dark blue to bright blue, and there is the sun.",
                 "N: We floated all the way to the top. I can see the sky."]},
        {"id": "reef-parade", "name": "Reef parade", "kind": "follow", "steps": 5, "finale": True,
         "sfx": ("A lively coral reef full of sea life, warm bustling underwater ambience with distant whale calls, welcoming, cinematic", 4),
         "intro": ["N: Our last stop is the big reef, and all our sea friends have come to say goodbye. Let's put on a show. Press each station as I call it.",
                   "N: The whole reef wants to see what our submarine can do. Listen for your station, and press the blinking button."],
         "win": ["N: The turtles are clapping their flippers. What a show.",
                 "N: The whole reef is waving goodbye. Time to float home."]},
        {"id": "dolphin-race", "name": "Dolphin race home", "kind": "chase", "catches": 5, "hops": 12, "finale": True,
         "sfx": ("A pod of dolphins racing alongside underwater, fast joyful rushes of water with bright dolphin clicks and whistles, "
                 "realistic and cinematic", 5),
         "loop": ("A dolphin leaping and splashing back into the sea, bright clean splash, high fidelity", 1.2),
         "intro": ["N: Splash and all the dolphins want to race us home. A light will hop from button to button. Each time you press it, we leap over a wave.",
                   "S: My whole family is here! Catch the hopping light to jump the waves with us!"],
         "win": ["N: What a race. The dolphins are leaping all around us, and there is the harbour.",
                 "S: We all won together! Best race ever!"]},
    ],
    "visitors": [
        {"id": "umbrella-crab", "name": "Umbrella crab", "line": "N: Oh. A little crab is walking sideways past the window. He is carrying a tiny umbrella."},
        {"id": "old-turtle", "name": "Old turtle", "line": "N: A very old, very slow turtle is paddling by. She has a garden of moss on her shell."},
        {"id": "pufferfish", "name": "Pufferfish", "line": "S: A pufferfish! He puffed up as round as a ball to say hello!"},
        {"id": "manta-ray", "name": "Manta ray", "line": "N: Look. A great manta ray is gliding over us, like a kite in the sky."},
        {"id": "boot-crab", "name": "Boot house", "line": "N: There is a yellow rain boot on the sand, and a hermit crab is living in it. What a cosy house."},
        {"id": "seahorse-family", "name": "Seahorse family", "line": "N: A family of seahorses is bobbing past in a line, biggest to smallest."},
        {"id": "starfish", "name": "Tumbling starfish", "line": "S: That starfish is turning slow somersaults along the sand! Round and round!"},
        {"id": "narwhal", "name": "Narwhal", "line": "N: A narwhal is swimming by, with one long twirly horn. He looks very pleased with it."},
        {"id": "reef-postman", "name": "Reef postman", "line": "N: Here comes a lobster with a bag of letters. He is the reef postman, and he is right on time."},
        {"id": "toothbrush-shark", "name": "Smiley shark", "line": "N: A friendly shark is showing us her big smile. Little fish are brushing her teeth for her."},
    ],
    "treasures": [
        {"id": "pearl", "name": "Shiny pearl", "icon": "🦪", "line": "N: It is a round white pearl, as smooth and shiny as the moon."},
        {"id": "gold-coin", "name": "Gold coin", "icon": "🪙", "line": "N: It is a gold coin from the old ship. It has a tiny anchor on it."},
        {"id": "singing-shell", "name": "Singing shell", "icon": "🐚", "line": "N: It is a curly shell. Hold it to your ear, and you can hear the sea."},
        {"id": "sea-star", "name": "Sea star", "icon": "⭐", "line": "N: It is a little golden star from the bottom of the sea. It twinkles under water."},
        {"id": "bottle-letter", "name": "Letter in a bottle", "icon": "📜", "line": "N: It is a letter in a bottle. It says, hello from far away."},
        {"id": "golden-key", "name": "Golden key", "icon": "🗝️", "line": "N: It is a golden key. I wonder which treasure chest it opens."},
        {"id": "ship-bell", "name": "Ship's bell", "icon": "🔔", "line": "N: It is the bell from the sunken ship. It still rings, very softly."},
        {"id": "compass", "name": "Compass", "icon": "🧭", "line": "N: It is a brass compass. Its little arrow always points the way home."},
        {"id": "little-anchor", "name": "Little anchor", "icon": "⚓", "line": "N: It is a little silver anchor, just the right size for a toy boat."},
        {"id": "coral-crown", "name": "Coral crown", "icon": "👑", "line": "N: It is a crown made of shells and coral. Who will wear it first?"},
        {"id": "sea-glass", "name": "Sea glass", "icon": "💎", "line": "N: It is a piece of sea glass, smooth and green, like a jewel."},
        {"id": "pink-coral", "name": "Pink coral", "icon": "🪸", "line": "N: It is a tiny branch of pink coral. It looks like a little tree."},
        {"id": "forever-bubble", "name": "Forever bubble", "icon": "🫧", "line": "S: It's a bubble that never pops! Look, there's a rainbow inside!"},
        {"id": "treasure-map", "name": "Treasure map", "icon": "🗺️", "line": "N: It is an old treasure map. There is a big red cross in the middle."},
        {"id": "captain-teapot", "name": "Captain's teapot", "icon": "🫖", "line": "N: It is a teapot from the old ship. A baby fish was having a nap inside."},
        {"id": "toy-fish", "name": "Squeaky fish", "icon": "🐟", "line": "S: It's a squeaky toy fish! Just for me! Thank you, crew!"},
    ],
}
