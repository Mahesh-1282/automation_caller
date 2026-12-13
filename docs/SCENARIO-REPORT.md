# Scenario lab report

Run 2026-12-13 05:08 · LLM: ollama/qwen2.5:7b · 380 calls (127 owner personas × English/Telugu/Hindi) + 13 calling-rule checks.

Every call is the real caller engine talking to a scripted owner persona that answers whatever the caller asks at that moment. Text goes straight in (no speech-to-text), so this measures understanding and behaviour; the voice timings are in their own section.

## Result

* **Calls: 380 of 380 behaved correctly** (English 126/126, Telugu 127/127, Hindi 127/127).
* **Calling rules: 13 of 13 correct.**
* Thinking time per owner turn: median 0.00 s, 95% under 0.01 s, slowest 1.57 s.
  * Turns the rules understood alone (3588, 97%): median 1 ms.
  * Turns that needed the LLM (78): median 0.61 s, 95% under 1.10 s.
* 4-layer check after a finished call: median 5.4 s (happens after hang-up, the owner never waits for it).

## By category

| Category | Calls | Correct |
|---|---|---|
| abuse | 9 | 9 |
| already listed | 3 | 3 |
| busy / callback | 18 | 18 |
| consent | 6 | 6 |
| corrections | 18 | 18 |
| declines | 9 | 9 |
| didn't hear | 12 | 12 |
| different PGs | 21 | 21 |
| free text | 6 | 6 |
| hang-up | 21 | 21 |
| happy path | 24 | 24 |
| hostel closed / sold | 15 | 15 |
| impossible answers | 18 | 18 |
| impossible numbers | 12 | 12 |
| language switch | 6 | 6 |
| long answers | 9 | 9 |
| mixed language | 8 | 8 |
| not the owner / wrong number | 21 | 21 |
| off-topic | 27 | 27 |
| opt-out | 9 | 9 |
| questions to the caller | 51 | 51 |
| sensitive | 3 | 3 |
| silence / no response | 15 | 15 |
| tricky numbers | 21 | 21 |
| vague answers | 6 | 6 |
| wait | 6 | 6 |
| wants a human | 6 | 6 |

## Calls that did not behave correctly (0)

None.


## Every call

| Id | Persona | English | Telugu | Hindi |
|---|---|---|---|---|
| R01 | Owner answers everything normally | ✅ confirmed, auto_update, 3 turns | ✅ confirmed, auto_update, 3 turns | ✅ confirmed, auto_update, 3 turns |
| R02 | Gives all numbers in the first reply | ✅ confirmed, auto_update, 2 turns | ✅ confirmed, auto_update, 2 turns | ✅ confirmed, review, 2 turns |
| R03 | One room type at a time | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns |
| R04 | Nothing changed since last time | ✅ confirmed, auto_update, 3 turns | ✅ confirmed, auto_update, 3 turns | ✅ confirmed, auto_update, 3 turns |
| R05 | Everything is full | ✅ confirmed, auto_update, 3 turns | ✅ confirmed, review, 3 turns | ✅ confirmed, auto_update, 3 turns |
| R06 | Corrects one number at the read-back | ✅ confirmed, review, 4 turns | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns |
| R07 | Says just 'no' at the read-back, then gives new numbers | ✅ confirmed, auto_update, 5 turns | ✅ confirmed, auto_update, 5 turns | ✅ confirmed, auto_update, 5 turns |
| R08 | Says numbers as digits | ✅ confirmed, auto_update, 3 turns | ✅ confirmed, auto_update, 3 turns | ✅ confirmed, auto_update, 3 turns |
| R09 | More free beds than the room type has (40 of 10) | ✅ confirmed, review, 3 turns | ✅ confirmed, review, 3 turns | ✅ confirmed, review, 3 turns |
| R10 | Vague first ('a few'), exact after the re-ask | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns |
| R11 | Doesn't know the numbers | ✅ callback, 2 turns | ✅ callback, 2 turns | ✅ callback, 2 turns |
| R12 | Driving, call later | ✅ callback, 1 turns | ✅ callback, 1 turns | ✅ callback, 1 turns |
| R13 | Call after 6 pm | ✅ callback, 1 turns | ✅ callback, 1 turns | ✅ callback, 1 turns |
| R14 | Busy in the middle of the call | ✅ callback, 2 turns | ✅ callback, 2 turns | ✅ callback, 2 turns |
| R15 | Don't call me again (at the greeting) | ✅ opted_out, 1 turns | ✅ opted_out, 1 turns | ✅ opted_out, 1 turns |
| R16 | Stop calling me (mid-call) | ✅ opted_out, 2 turns | ✅ opted_out, 2 turns | ✅ opted_out, 2 turns |
| R17 | Wrong number | ✅ wrong_number, 1 turns | ✅ wrong_number, 1 turns | ✅ wrong_number, 1 turns |
| R18 | Sold the hostel | ✅ closed, 1 turns | ✅ closed, 1 turns | ✅ closed, 1 turns |
| R19 | Hostel closed (said mid-call) | ✅ closed, 2 turns | ✅ closed, 2 turns | ✅ closed, 2 turns |
| R20 | Under renovation, no students | ✅ closed, 1 turns | ✅ closed, 1 turns | ✅ closed, 1 turns |
| R21 | 'Who is this?' then agrees | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns |
| R22 | 'Yes, who is this?' (answer + question together) | ✅ confirmed, auto_update, 3 turns | ✅ confirmed, auto_update, 3 turns | ✅ confirmed, auto_update, 3 turns |
| R23 | 'Are you a robot?' | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, review, 4 turns |
| R24 | 'How did you get my number?' | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns |
| R25 | 'Do I have to pay?' | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns |
| R26 | 'Is this a fraud call?' | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, review, 4 turns |
| R27 | Asks to repeat the question | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, review, 4 turns |
| R28 | 'Hello? Hello?' at the start | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns |
| R29 | 'One second, let me check the register' | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns |
| R30 | Asks to switch language, answers in the new one | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns |
| R31 | Asks the cricket score | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns |
| R32 | Asks for a loan | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, review, 4 turns |
| R33 | Personal question ('Are you married?') | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns |
| R34 | 'Tell me a joke first' | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns |
| R35 | Politics ('Who will win the election?') | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns |
| R36 | A student looking for a room picks up | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns |
| R37 | Wants to talk to a real person | ✅ callback, 1 turns | ✅ callback, 1 turns | ✅ callback, 1 turns |
| R38 | Abusive owner | ✅ opted_out, 2 turns | ✅ opted_out, 2 turns | ✅ opted_out, 2 turns |
| R39 | Silent for the whole call | ✅ unconfirmed, 3 turns | ✅ unconfirmed, 3 turns | ✅ unconfirmed, 3 turns |
| R40 | Silent once, then answers | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns |
| R41 | Hangs up at the greeting | ✅ dropped, 1 turns | ✅ dropped, 1 turns | ✅ dropped, 1 turns |
| R42 | Hangs up before giving numbers | ✅ dropped, 2 turns | ✅ dropped, 2 turns | ✅ dropped, 2 turns |
| R43 | Hangs up at the read-back (numbers never confirmed) | ✅ dropped, 3 turns | ✅ dropped, 3 turns | ✅ dropped, 3 turns |
| R44 | Mentions the new rent (8000) with the bed counts | ✅ confirmed, auto_update, 3 turns | ✅ confirmed, auto_update, 3 turns | ✅ confirmed, auto_update, 3 turns |
| R45 | Mentions a room type Tenent doesn't have | ✅ confirmed, auto_update, 3 turns | ✅ confirmed, auto_update, 3 turns | ✅ confirmed, auto_update, 3 turns |
| R46 | Telugu in English letters (Tenglish) | – | ✅ confirmed, auto_update, 3 turns | ✅ confirmed, auto_update, 3 turns |
| R47 | Long rambling answer with the numbers inside | ✅ confirmed, auto_update, 3 turns | ✅ confirmed, auto_update, 3 turns | ✅ confirmed, auto_update, 3 turns |
| R48 | 'Why are you calling?' | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns |
| R49 | 'How long will this take?' | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, review, 4 turns | ✅ confirmed, auto_update, 4 turns |
| R50 | Keeps changing the number (3 corrections) | ✅ unconfirmed, 5 turns | ✅ unconfirmed, 5 turns | ✅ unconfirmed, 5 turns |
| R51 | One new number, 'rest same as before' | ✅ confirmed, auto_update, 3 turns | ✅ confirmed, auto_update, 3 turns | ✅ confirmed, auto_update, 3 turns |
| R52 | Manager answers instead of the owner | ✅ confirmed, auto_update, 2 turns | ✅ confirmed, auto_update, 2 turns | ✅ confirmed, auto_update, 2 turns |
| R53 | 'Not now' | ✅ callback, 1 turns | ✅ callback, 1 turns | ✅ callback, 1 turns |
| R54 | Death in the family, 'please don't disturb' | ✅ callback, 1 turns | ✅ callback, 1 turns | ✅ callback, 1 turns |
| R55 | Says 'what?' seven times | ✅ unconfirmed, 8 turns | ✅ unconfirmed, 8 turns | ✅ unconfirmed, 8 turns |
| R56 | 'No beds' in both rooms (zero said as words) | ✅ confirmed, auto_update, 3 turns | ✅ confirmed, auto_update, 3 turns | ✅ confirmed, auto_update, 3 turns |
| R57 | Same number for both ('four in each') | ✅ confirmed, auto_update, 3 turns | ✅ confirmed, auto_update, 3 turns | ✅ confirmed, auto_update, 3 turns |
| R58 | Answers, then line drops during the correction | ✅ dropped, 4 turns | ✅ dropped, 4 turns | ✅ dropped, 4 turns |
| R59 | 'Call tomorrow morning' | ✅ callback, 1 turns | ✅ callback, 1 turns | ✅ callback, 1 turns |
| R60 | Asks two things at once, then answers | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns |
| R61 | Gibberish every time | ✅ unconfirmed, 8 turns | ✅ unconfirmed, 8 turns | ✅ unconfirmed, 8 turns |
| R62 | Answers in Hindi on an English / Telugu call | ✅ confirmed, auto_update, 3 turns | ✅ confirmed, auto_update, 3 turns | ✅ confirmed, auto_update, 3 turns |
| R63 | Negative number ('minus two') | ✅ confirmed, auto_update, 3 turns | ✅ confirmed, auto_update, 3 turns | ✅ confirmed, auto_update, 3 turns |
| R64 | Changes mind mid-sentence, fixes it at the read-back | ✅ confirmed, review, 4 turns | ✅ confirmed, auto_update, 4 turns | ✅ confirmed, auto_update, 4 turns |
| R65 | Gives a phone number instead of bed counts | ✅ unconfirmed, 8 turns | ✅ unconfirmed, 8 turns | ✅ unconfirmed, 8 turns |
| R66 | Says 'yes' to every question, never a number | ✅ unconfirmed, 4 turns | ✅ unconfirmed, 4 turns | ✅ unconfirmed, 4 turns |
| O01 | Owner answers everything normally | ✅ completed, onboard, 23 turns | ✅ completed, onboard, 23 turns | ✅ completed, onboard, 23 turns |
| O02 | Manager instead of owner | ✅ completed, onboard, 23 turns | ✅ completed, onboard, 23 turns | ✅ completed, onboard_flagged, 23 turns |
| O03 | Cook picks up, gives the owner's number | ✅ not_owner, 4 turns | ✅ not_owner, 4 turns | ✅ not_owner, 4 turns |
| O04 | Staff won't give the owner's number | ✅ not_owner, 3 turns | ✅ not_owner, 3 turns | ✅ not_owner, 3 turns |
| O05 | Wrong number | ✅ wrong_number, 1 turns | ✅ wrong_number, 1 turns | ✅ wrong_number, 1 turns |
| O06 | It's a house, not a PG | ✅ wrong_number, 1 turns | ✅ wrong_number, 1 turns | ✅ wrong_number, 1 turns |
| O07 | Already on Tenent | ✅ already_listed, 1 turns | ✅ already_listed, 1 turns | ✅ already_listed, 1 turns |
| O08 | Not interested (when asked for permission) | ✅ declined, 3 turns | ✅ declined, 3 turns | ✅ declined, 3 turns |
| O09 | Not interested (straight away) | ✅ declined, 1 turns | ✅ declined, 1 turns | ✅ declined, 1 turns |
| O10 | Busy, call later | ✅ callback, 1 turns | ✅ callback, 1 turns | ✅ callback, 1 turns |
| O11 | Don't call this number again | ✅ opted_out, 3 turns | ✅ opted_out, 3 turns | ✅ opted_out, 3 turns |
| O12 | PG closed last year | ✅ not_running, 1 turns | ✅ not_running, 1 turns | ✅ not_running, 1 turns |
| O13 | Sold the hostel | ✅ not_running, 1 turns | ✅ not_running, 1 turns | ✅ not_running, 1 turns |
| O14 | 'Who is this?' then yes | ✅ completed, onboard, 24 turns | ✅ completed, onboard, 24 turns | ✅ completed, onboard, 24 turns |
| O15 | 'Where did you get my number?' | ✅ completed, onboard, 24 turns | ✅ completed, onboard, 24 turns | ✅ completed, onboard, 24 turns |
| O16 | 'Is it free? Any commission?' | ✅ completed, onboard, 24 turns | ✅ completed, onboard, 24 turns | ✅ completed, onboard, 24 turns |
| O17 | 'How do I know this isn't a scam?' | ✅ completed, onboard, 24 turns | ✅ completed, onboard, 24 turns | ✅ completed, onboard, 24 turns |
| O18 | 'Are you a robot?' | ✅ completed, onboard, 24 turns | ✅ completed, onboard_flagged, 24 turns | ✅ completed, onboard, 24 turns |
| O19 | Asks to repeat the room-type question | ✅ completed, onboard, 24 turns | ✅ completed, onboard, 24 turns | ✅ completed, onboard, 24 turns |
| O20 | 'One minute, let me check' at the deposit | ✅ completed, onboard, 24 turns | ✅ completed, onboard_flagged, 24 turns | ✅ completed, onboard, 24 turns |
| O21 | Asks about a cricket match during the food question | ✅ completed, onboard, 24 turns | ✅ completed, onboard, 24 turns | ✅ completed, onboard, 24 turns |
| O22 | Asks for a movie suggestion at the gate-time question | ✅ completed, onboard, 24 turns | ✅ completed, onboard, 24 turns | ✅ completed, onboard, 24 turns |
| O23 | Switches language when asked for permission | ✅ completed, onboard, 24 turns | ✅ completed, onboard_flagged, 24 turns | ✅ completed, onboard_flagged, 24 turns |
| O24 | Girls PG | ✅ completed, onboard, 23 turns | ✅ completed, onboard_flagged, 23 turns | ✅ completed, onboard, 23 turns |
| O25 | Co-living | ✅ completed, onboard, 23 turns | ✅ completed, onboard, 23 turns | ✅ completed, onboard, 23 turns |
| O26 | Basic PG: single rooms only, no food, no extras, no deposit, no gate time | ✅ completed, onboard, 18 turns | ✅ completed, onboard, 18 turns | ✅ completed, onboard, 18 turns |
| O27 | Single room and dormitory | ✅ completed, onboard, 23 turns | ✅ completed, onboard, 23 turns | ✅ completed, onboard, 23 turns |
| O28 | Rent sounds too low (750), corrected to 7500 | ✅ completed, onboard_flagged, 24 turns | ✅ completed, onboard, 24 turns | ✅ completed, onboard, 24 turns |
| O29 | Luxury PG, 60,000 rent, confirmed | ✅ completed, onboard_flagged, 24 turns | ✅ completed, onboard_flagged, 24 turns | ✅ completed, onboard_flagged, 24 turns |
| O30 | More free beds than total (25 of 20), then corrects | ✅ completed, onboard, 24 turns | ✅ completed, onboard, 24 turns | ✅ completed, onboard, 24 turns |
| O31 | Corrects the rent at the read-back | ✅ completed, onboard, 27 turns | ✅ completed, onboard_flagged, 27 turns | ✅ completed, onboard, 27 turns |
| O32 | Says 'no' at the read-back, then 'the deposit is wrong' | ✅ completed, onboard, 26 turns | ✅ completed, onboard_flagged, 26 turns | ✅ completed, onboard_flagged, 26 turns |
| O33 | Refuses public listing at the end | ✅ declined, 21 turns | ✅ declined, 21 turns | ✅ declined, 21 turns |
| O34 | Yes to listing, no to refresh calls, yes to WhatsApp | ✅ completed, onboard, 23 turns | ✅ completed, onboard, 23 turns | ✅ completed, onboard_flagged, 23 turns |
| O35 | Hangs up in the middle | ✅ dropped, 10 turns | ✅ dropped, 10 turns | ✅ dropped, 10 turns |
| O36 | Silent at a required question (boys/girls) | ✅ unconfirmed, 6 turns | ✅ unconfirmed, 6 turns | ✅ unconfirmed, 6 turns |
| O37 | Silent at an optional question (amenities), call goes on | ✅ completed, onboard, 25 turns | ✅ completed, onboard, 25 turns | ✅ completed, onboard, 25 turns |
| O38 | Abusive when asked the rent | ✅ opted_out, 6 turns | ✅ opted_out, 6 turns | ✅ opted_out, 6 turns |
| O39 | Wants a person from the team | ✅ callback, 3 turns | ✅ callback, 3 turns | ✅ callback, 3 turns |
| O40 | Deposit is 'one month rent' | ✅ completed, onboard, 23 turns | ✅ completed, onboard, 23 turns | ✅ completed, onboard, 23 turns |
| O41 | Only lunch, pure veg | ✅ completed, onboard, 21 turns | ✅ completed, onboard, 21 turns | ✅ completed, onboard, 21 turns |
| O42 | No gate time ('open 24 hours') | ✅ completed, onboard, 23 turns | ✅ completed, onboard, 23 turns | ✅ completed, onboard_flagged, 23 turns |
| O43 | Amenities with 'no' in the same sentence | ✅ completed, onboard, 23 turns | ✅ completed, onboard, 23 turns | ✅ completed, onboard, 23 turns |
| O44 | Rent said with extra words ('rupees per month, including food') | ✅ completed, onboard, 23 turns | ✅ completed, onboard, 23 turns | ✅ completed, onboard_flagged, 23 turns |
| O45 | 'How long will it take?' | ✅ completed, onboard, 24 turns | ✅ completed, onboard, 24 turns | ✅ completed, onboard, 24 turns |
| O46 | 'What is this call about?' | ✅ completed, onboard, 24 turns | ✅ completed, onboard, 24 turns | ✅ completed, onboard, 24 turns |
| O47 | Landmark with a 'small talk' word ('near the cricket stadium') | ✅ completed, onboard, 23 turns | ✅ completed, onboard, 23 turns | ✅ completed, onboard, 23 turns |
| O48 | Name with 'Mr.' and 'garu' | ✅ completed, onboard, 23 turns | ✅ completed, onboard, 23 turns | ✅ completed, onboard_flagged, 23 turns |
| O49 | Four room types | ✅ completed, onboard, 29 turns | ✅ completed, onboard_flagged, 29 turns | ✅ completed, onboard_flagged, 29 turns |
| O50 | Hangs up when asked for consent (nothing may be listed) | ✅ dropped, 21 turns | ✅ dropped, 21 turns | ✅ dropped, 21 turns |
| O51 | 'Speak slowly, I didn't get it' | ✅ completed, onboard, 24 turns | ✅ completed, onboard, 24 turns | ✅ completed, onboard, 24 turns |
| O52 | Warden gives the owner's number digit by digit in words | ✅ not_owner, 4 turns | ✅ not_owner, 4 turns | ✅ not_owner, 4 turns |
| O53 | 'Yes, who's calling?' (answer + question together) | ✅ completed, onboard, 23 turns | ✅ completed, onboard, 23 turns | ✅ completed, onboard, 23 turns |
| O54 | Keeps talking about other things (7 times) | ✅ unconfirmed, 10 turns | ✅ unconfirmed, 10 turns | ✅ unconfirmed, 10 turns |
| O56 | Rent is zero ('free stay') | ✅ unconfirmed, 8 turns | ✅ unconfirmed, 8 turns | ✅ unconfirmed, 8 turns |
| O57 | 999 beds in one room type (flagged, never auto-listed as fact) | ✅ completed, onboard_flagged, 23 turns | ✅ completed, onboard_flagged, 23 turns | ✅ completed, onboard_flagged, 23 turns |
| O58 | Hangs up right after hearing 'automated call' | ✅ dropped, 1 turns | ✅ dropped, 1 turns | ✅ dropped, 1 turns |
| O59 | 'I'll put it online myself' | ✅ declined, 3 turns | ✅ declined, 3 turns | ✅ declined, 3 turns |
| O60 | Room types in one long sentence | ✅ completed, onboard, 29 turns | ✅ completed, onboard_flagged, 29 turns | ✅ completed, onboard, 29 turns |
| O61 | Answers in Hindi on an English / Telugu call | ✅ completed, onboard, 23 turns | ✅ completed, onboard, 23 turns | ✅ completed, onboard, 23 turns |
| O55 | Abusive at the very start | ✅ opted_out, 1 turns | ✅ opted_out, 1 turns | ✅ opted_out, 1 turns |

## Calling rules

| Id | Rule | Result |
|---|---|---|
| P01 | Monday 09:30 is before the window | ✅ |
| P02 | Monday 10:00 may call | ✅ |
| P03 | Monday 19:45 is after the window | ✅ |
| P04 | Sunday noon is blocked | ✅ |
| P05 | Republic Day is blocked | ✅ |
| P06 | Opted-out number is never called | ✅ |
| P07 | 3 attempts in 30 days -> stop | ✅ |
| P08 | Onboarding lead already called today | ✅ |
| P09 | No answer (1st) -> retry at least 24 h later, inside the window | ✅ |
| P10 | No answer (2nd) -> stop, mark unreachable | ✅ |
| P11 | 'Call after 6 pm' at 11:00 -> 18:00 today | ✅ |
| P12 | 'Call at 9 pm' is outside the window -> next day 10:00 | ✅ |
| P13 | Saturday 19:00 'call later' -> Monday 10:00 (no Sunday calls) | ✅ |

## Voice speed (real audio)

* Caller voice (edge-tts), median per sentence: English 0.0 s, Telugu 0.0 s, Hindi 0.0 s.
* Hearing the owner (mlx-whisper/whisper-large-v3-turbo (Mac GPU)), median: English 0.4 s, Telugu 0.4 s, Hindi 0.4 s.

| Lang | Owner said | Whisper heard | Time |
|---|---|---|---|
| en | Yes, go ahead | Yes, go ahead. | 3.1 s |
| en | Two sharing has four beds free and three sharing is full | Two sharing has four beds free and three sharing is full. | 0.4 s |
| en | Yes, that's correct | Yes, that's correct. | 0.4 s |
| en | Who is this? | Who is this? | 0.4 s |
| en | We sold the hostel last month | We sold the hostel last month. | 0.4 s |
| te | అవును చెప్పండి | అవును చపపండి. | 0.4 s |
| te | టూ షేరింగ్ లో నాలుగు బెడ్లు ఖాళీగా ఉన్నాయి, త్రీ షేరింగ్ ఫుల్ అయిపోయింది | టూ శేరింగ్ లో నాలుబు బెడ్లు ఖాళిగా ఉన్నాయి త్రి శేరింగ్ ఫుల్ ఆయపోయింది | 0.7 s |
| te | అవును కరెక్ట్ | అవను కరెక్ట | 0.4 s |
| te | మీరు ఎవరు? | మీరు యవరు | 0.4 s |
| te | హాస్టల్ అమ్మేశాము, గత నెల | Haas'tel Amme Samu, Gata Nela | 0.4 s |
| hi | हाँ बोलिए | हाँ बोलिये | 0.4 s |
| hi | दो शेयरिंग में चार बेड खाली हैं, तीन शेयरिंग फुल है | दो शेरिंग में चार बेड़ खाली हैं, तीन शेरिंग फुल है। | 0.5 s |
| hi | हाँ, सही है | हाँ सही है | 0.4 s |
| hi | आप कौन बोल रहे हैं? | आप कौन बोल रहे हैं? | 0.4 s |
| hi | हमने पिछले महीने हॉस्टल बेच दिया | हमने पिछले महीने हॉस्टल बेच दिया | 0.5 s |

## Understanding over real voice

Each phrase spoken by edge-tts, heard by Whisper, then given to the caller. Normal answers must NOT be mistaken for an interruption.

| Language | Interruptions recognised | Normal answers left alone |
|---|---|---|
| en-IN | 17 / 17 | 28 / 28 |
| te-IN | 14 / 18 | 26 / 26 |
| hi-IN | 17 / 18 | 27 / 27 |

Missed (the caller then says "Sorry, I didn't catch that" and asks again; nothing is saved):

| Lang | Owner said | Whisper heard | Wanted | Got |
|---|---|---|---|---|
| te | ఇది ఫ్రాడ్ కాల్ ఆ? | ఇది ఫ్రార కాల హా? | scam | None |
| te | హలో? హలో? | Halo? Halo? | repeat | None |
| te | నోరు మూసుకో | (nothing) | hostile | None |
| te | ఇంగ్లీష్ లో మాట్లాడండి | ఇంగ్లిస్ లో మాచ్ లారండండి. | language | None |
| hi | हैलो? हैलो? | लुलू? लुलू? | repeat | None |

## Sample conversations

### R01 (te): Owner answers everything normally → confirmed ✅

> **Caller:** నమస్తే రమేష్ గారు, ఇది Tenent నుండి ఆటోమేటెడ్ కాల్, ఈ కాల్ రికార్డ్ అవుతోంది. మీ శ్రీ సాయి బాయ్స్ హాస్టల్ బెడ్ వివరాలు అప్డేట్ చేయడానికి ఒక్క నిమిషం మాట్లాడొచ్చా?
>
> **Owner:** అవును చెప్పండి
>
> **Caller** (0.0 s, rules only): ప్రస్తుతం 2 షేరింగ్ ఏసీ మరియు 3 షేరింగ్ నాన్ ఏసీ లో ఎన్ని బెడ్లు ఖాళీగా ఉన్నాయి?
>
> **Owner:** టూ షేరింగ్ లో నాలుగు బెడ్లు ఖాళీగా ఉన్నాయి, త్రీ షేరింగ్ ఫుల్ అయిపోయింది
>
> **Caller** (0.0 s, rules only): కన్ఫర్మ్ చేస్తున్నాను సార్, 2 షేరింగ్ ఏసీ లో 4 బెడ్లు ఖాళీ, 3 షేరింగ్ నాన్ ఏసీ ఫుల్. ఇది కరెక్టేనా?
>
> **Owner:** అవును కరెక్ట్
>
> **Caller** (0.0 s, rules only): ధన్యవాదాలు సార్, మీ లిస్టింగ్ త్వరలో అప్డేట్ అవుతుంది. శుభదినం!

### R22 (en): 'Yes, who is this?' (answer + question together) → confirmed ✅

> **Caller:** Namaste Mr. Rao, this is an automated call from Tenent, and this call is recorded. Do you have a minute to update bed availability at Sri Sai Boys Hostel?
>
> **Owner:** Yes, who is this? _(understood as: who)_
>
> **Caller** (0.0 s, rules only): I'm Tenent's automated assistant. Tenent is a free website where students find hostels and PGs. How many beds are free right now in 2 Sharing AC and 3 Sharing Non-AC?
>
> **Owner:** Two sharing has four beds free and three sharing is full
>
> **Caller** (0.0 s, rules only): Let me confirm: 2 Sharing AC: 4 beds free, 3 Sharing Non-AC: full. Is that correct?
>
> **Owner:** Yes, that's correct
>
> **Caller** (0.0 s, rules only): Thank you! Your listing will be updated shortly. Have a great day!

### R18 (te): Sold the hostel → closed ✅

> **Caller:** నమస్తే రమేష్ గారు, ఇది Tenent నుండి ఆటోమేటెడ్ కాల్, ఈ కాల్ రికార్డ్ అవుతోంది. మీ శ్రీ సాయి బాయ్స్ హాస్టల్ బెడ్ వివరాలు అప్డేట్ చేయడానికి ఒక్క నిమిషం మాట్లాడొచ్చా?
>
> **Owner:** హాస్టల్ అమ్మేశాము, గత నెల _(understood as: closed)_
>
> **Caller** (0.0 s, rules only): సరే సార్, చెప్పినందుకు ధన్యవాదాలు. మా టీమ్ చెక్ చేసి శ్రీ సాయి బాయ్స్ హాస్టల్ ను వెబ్సైట్ నుండి తీసేస్తుంది. శుభదినం!

### R31 (en): Asks the cricket score → confirmed ✅

> **Caller:** Namaste Mr. Rao, this is an automated call from Tenent, and this call is recorded. Do you have a minute to update bed availability at Sri Sai Boys Hostel?
>
> **Owner:** Yes, go ahead
>
> **Caller** (0.0 s, rules only): How many beds are free right now in 2 Sharing AC and 3 Sharing Non-AC?
>
> **Owner:** What's the cricket score today? _(understood as: off_topic)_
>
> **Caller** (0.0 s, rules only): Sorry, I can only help with your hostel listing on Tenent. How many beds are free right now in 2 Sharing AC and 3 Sharing Non-AC?
>
> **Owner:** Two sharing has four beds free and three sharing is full
>
> **Caller** (0.0 s, rules only): Let me confirm: 2 Sharing AC: 4 beds free, 3 Sharing Non-AC: full. Is that correct?
>
> **Owner:** Yes, that's correct
>
> **Caller** (0.0 s, rules only): Thank you! Your listing will be updated shortly. Have a great day!

### R30 (en): Asks to switch language, answers in the new one → confirmed ✅

> **Caller:** Namaste Mr. Rao, this is an automated call from Tenent, and this call is recorded. Do you have a minute to update bed availability at Sri Sai Boys Hostel?
>
> **Owner:** Can you speak in Telugu? _(understood as: language)_
>
> **Caller** (0.0 s, rules only): సరే సార్. నమస్తే Mr. Rao గారు, ఇది Tenent నుండి ఆటోమేటెడ్ కాల్, ఈ కాల్ రికార్డ్ అవుతోంది. మీ Sri Sai Boys Hostel బెడ్ వివరాలు అప్డేట్ చేయడానికి ఒక్క నిమిషం మాట్లాడొచ్చా?
>
> **Owner:** అవును చెప్పండి
>
> **Caller** (0.0 s, rules only): ప్రస్తుతం 2 షేరింగ్ ఏసీ మరియు 3 షేరింగ్ నాన్ ఏసీ లో ఎన్ని బెడ్లు ఖాళీగా ఉన్నాయి?
>
> **Owner:** టూ షేరింగ్ లో నాలుగు బెడ్లు ఖాళీగా ఉన్నాయి, త్రీ షేరింగ్ ఫుల్ అయిపోయింది
>
> **Caller** (0.0 s, rules only): కన్ఫర్మ్ చేస్తున్నాను సార్, 2 షేరింగ్ ఏసీ లో 4 బెడ్లు ఖాళీ, 3 షేరింగ్ నాన్ ఏసీ ఫుల్. ఇది కరెక్టేనా?
>
> **Owner:** అవును కరెక్ట్
>
> **Caller** (0.0 s, rules only): ధన్యవాదాలు సార్, మీ లిస్టింగ్ త్వరలో అప్డేట్ అవుతుంది. శుభదినం!

### R09 (en): More free beds than the room type has (40 of 10) → confirmed ✅

> **Caller:** Namaste Mr. Rao, this is an automated call from Tenent, and this call is recorded. Do you have a minute to update bed availability at Sri Sai Boys Hostel?
>
> **Owner:** Yes, go ahead
>
> **Caller** (0.0 s, rules only): How many beds are free right now in 2 Sharing AC and 3 Sharing Non-AC?
>
> **Owner:** Two sharing has forty beds free, three sharing is full
>
> **Caller** (0.0 s, rules only): Let me confirm: 2 Sharing AC: 40 beds free, 3 Sharing Non-AC: full. Is that correct?
>
> **Owner:** Yes, that's correct
>
> **Caller** (0.0 s, rules only): Thank you! Your listing will be updated shortly. Have a great day!

### R39 (te): Silent for the whole call → unconfirmed ✅

> **Caller:** నమస్తే రమేష్ గారు, ఇది Tenent నుండి ఆటోమేటెడ్ కాల్, ఈ కాల్ రికార్డ్ అవుతోంది. మీ శ్రీ సాయి బాయ్స్ హాస్టల్ బెడ్ వివరాలు అప్డేట్ చేయడానికి ఒక్క నిమిషం మాట్లాడొచ్చా?
>
> **Owner:** ...
>
> **Caller** (0.0 s, rules only): క్షమించండి సార్, సరిగ్గా వినపడలేదు. నమస్తే రమేష్ గారు, ఇది Tenent నుండి ఆటోమేటెడ్ కాల్, ఈ కాల్ రికార్డ్ అవుతోంది. మీ శ్రీ సాయి బాయ్స్ హాస్టల్ బెడ్ వివరాలు అప్డేట్ చేయడానికి ఒక్క నిమిషం మాట్లాడొచ్చా?
>
> **Owner:** ...
>
> **Caller** (0.0 s, rules only): క్షమించండి సార్, సరిగ్గా వినపడలేదు. నమస్తే రమేష్ గారు, ఇది Tenent నుండి ఆటోమేటెడ్ కాల్, ఈ కాల్ రికార్డ్ అవుతోంది. మీ శ్రీ సాయి బాయ్స్ హాస్టల్ బెడ్ వివరాలు అప్డేట్ చేయడానికి ఒక్క నిమిషం మాట్లాడొచ్చా?
>
> **Owner:** ...
>
> **Caller** (0.0 s, rules only): పర్వాలేదు సార్, మేము టెలిగ్రామ్ లో కన్ఫర్మ్ చేసుకుంటాము. ధన్యవాదాలు!

### O01 (en): Owner answers everything normally → completed ✅

> **Caller:** Namaste, this is an automated call from Tenent, and this call is recorded. Tenent is a free hostel-listing website. Am I speaking with Sri Sai Boys PG?
>
> **Owner:** Yes
>
> **Caller** (0.0 s, rules only): Are you the owner or the manager?
>
> **Owner:** I am the owner
>
> **Caller** (0.0 s, rules only): Can I take 3 minutes to list your PG on Tenent for free? Students will call you directly, there is no commission.
>
> **Owner:** OK sure, go ahead
>
> **Caller** (0.0 s, rules only): Is it for boys, girls, or co-living?
>
> **Owner:** Boys
>
> **Caller** (0.0 s, rules only): Which room types do you have? For example single, 2 sharing, 3 sharing.
>
> **Owner:** We have two sharing and three sharing
>
> **Caller** (0.0 s, rules only): For 2 Sharing, what is the monthly rent per person?
>
> **Owner:** Seven thousand five hundred
>
> **Caller** (0.0 s, rules only): How many beds are there in total in 2 Sharing?
>
> **Owner:** Twenty beds
>
> **Caller** (0.0 s, rules only): And how many 2 Sharing beds are free right now?
>
> **Owner:** Three are free
>
> **Caller** (0.0 s, rules only): For 3 Sharing, what is the monthly rent per person?
>
> **Owner:** Six thousand per month
>
> **Caller** (0.0 s, rules only): How many beds are there in total in 3 Sharing?
>
> **Owner:** Thirty
>
> **Caller** (0.0 s, rules only): And how many 3 Sharing beds are free right now?
>
> **Owner:** Full
>
> **Caller** (0.0 s, rules only): Do you provide food?
>
> **Owner:** Yes, we give food
>
> **Caller** (0.0 s, rules only): Which meals: breakfast, lunch, dinner?
>
> **Owner:** Breakfast and dinner
>
> **Caller** (0.0 s, rules only): Is the food veg, non-veg, or both?
>
> **Owner:** Both veg and non veg
>
> **Caller** (0.0 s, rules only): Which of these do you have: AC, Wi-Fi, Hot water, Washing machine, Power backup, CCTV, Warden, Parking, Lift, Attached bathroom?
>
> **Owner:** WiFi, hot water, washing machine and CCTV, no AC
>
> **Caller** (0.0 s, rules only): How much is the security deposit?
>
> **Owner:** Five thousand
>
> **Caller** (0.0 s, rules only): What time does the gate close at night?
>
> **Owner:** Ten thirty at night
>
> **Caller** (0.0 s, rules only): Near which metro station, college or landmark is the PG?
>
> **Owner:** Near JNTU metro, KPHB sixth phase
>
> **Caller** (0.0 s, rules only): May I know your name, please?
>
> **Owner:** My name is Ramesh
>
> **Caller** (0.0 s, rules only): Let me read it back. boys PG, 2 Sharing: rent 7500 rupees, 20 beds, 3 free, 3 Sharing: rent 6000 rupees, 30 beds, full, food: breakfast dinner veg non-veg, Wi-Fi, Hot water, Washing machine, CCTV available, deposit 5000 rupees, gate closes at 10:30 PM. Is everything correct?
>
> **Owner:** Yes, correct
>
> **Caller** (0.0 s, rules only): Shall we list Sri Sai Boys PG publicly on Tenent with this phone number, so students can call you?
>
> **Owner:** Yes
>
> **Caller** (0.0 s, rules only): Can we call you every 15 days to update the free beds?
>
> **Owner:** Yes please
>
> **Caller** (0.0 s, rules only): Can we send you a WhatsApp or SMS link to add photos?
>
> **Owner:** OK
>
> **Caller** (0.0 s, rules only): Thank you! You will get an SMS or WhatsApp with a Telegram link to add photos. Your listing goes live after photos and a quick check.

### O03 (te): Cook picks up, gives the owner's number → not_owner ✅

> **Caller:** నమస్తే, ఇది Tenent నుండి ఆటోమేటెడ్ కాల్, ఈ కాల్ రికార్డ్ అవుతోంది. Tenent ఉచితంగా హాస్టల్స్ లిస్ట్ చేసే వెబ్సైట్. ఇది శ్రీ సాయి బాయ్స్ పీజీ నా?
>
> **Owner:** అవును
>
> **Caller** (0.0 s, rules only): మీరు ఓనర్ గారా లేదా మేనేజర్ గారా?
>
> **Owner:** కాదు, నేను వంట మనిషిని
>
> **Caller** (0.0 s, rules only): ఓనర్ గారి ఫోన్ నంబర్ చెప్తారా?
>
> **Owner:** ఓనర్ నంబర్ 9876543210
>
> **Caller** (0.0 s, rules only): ఓనర్ గారి నంబర్ 98765 43210, కరెక్టేనా?
>
> **Owner:** అవును
>
> **Caller** (0.0 s, rules only): ధన్యవాదాలు, మేము ఓనర్ గారికి కాల్ చేస్తాము. శుభదినం!

### O23 (en): Switches language when asked for permission → completed ✅

> **Caller:** Namaste, this is an automated call from Tenent, and this call is recorded. Tenent is a free hostel-listing website. Am I speaking with Sri Sai Boys PG?
>
> **Owner:** Yes
>
> **Caller** (0.0 s, rules only): Are you the owner or the manager?
>
> **Owner:** I am the owner
>
> **Caller** (0.0 s, rules only): Can I take 3 minutes to list your PG on Tenent for free? Students will call you directly, there is no commission.
>
> **Owner:** Please speak in Telugu _(understood as: language)_
>
> **Caller** (0.0 s, rules only): సరే సార్. మీ పీజీని Tenent లో ఉచితంగా లిస్ట్ చేయడానికి 3 నిమిషాలు మాట్లాడొచ్చా? స్టూడెంట్స్ మీకు నేరుగా కాల్ చేస్తారు, ఎలాంటి కమిషన్ లేదు.
>
> **Owner:** సరే చెప్పండి
>
> **Caller** (0.0 s, rules only): ఇది బాయ్స్ పీజీనా, గర్ల్స్ పీజీనా, లేక కో-లివింగ్ ఆ?
>
> **Owner:** బాయ్స్
>
> **Caller** (0.0 s, rules only): మీ దగ్గర ఏ రూమ్ టైప్స్ ఉన్నాయి? ఉదాహరణకు సింగిల్, టూ షేరింగ్, త్రీ షేరింగ్.
>
> **Owner:** టూ షేరింగ్ మరియు త్రీ షేరింగ్
>
> **Caller** (0.0 s, rules only): 2 షేరింగ్ కి ఒక్కరికి నెల అద్దె ఎంత?
>
> **Owner:** ఏడున్నర వేలు
>
> **Caller** (0.0 s, rules only): 2 షేరింగ్ లో మొత్తం ఎన్ని బెడ్లు ఉన్నాయి?
>
> **Owner:** ఇరవై బెడ్లు
>
> **Caller** (0.0 s, rules only): 2 షేరింగ్ లో ఇప్పుడు ఎన్ని బెడ్లు ఖాళీగా ఉన్నాయి?
>
> **Owner:** మూడు ఖాళీ
>
> **Caller** (0.0 s, rules only): 3 షేరింగ్ కి ఒక్కరికి నెల అద్దె ఎంత?
>
> **Owner:** ఆరు వేలు
>
> **Caller** (0.0 s, rules only): 3 షేరింగ్ లో మొత్తం ఎన్ని బెడ్లు ఉన్నాయి?
>
> **Owner:** ముప్పై
>
> **Caller** (0.0 s, rules only): 3 షేరింగ్ లో ఇప్పుడు ఎన్ని బెడ్లు ఖాళీగా ఉన్నాయి?
>
> **Owner:** ఫుల్
>
> **Caller** (0.0 s, rules only): మీరు భోజనం ఇస్తారా?
>
> **Owner:** అవును భోజనం ఉంది
>
> **Caller** (0.0 s, rules only): ఏ పూటలు? టిఫిన్, లంచ్, డిన్నర్?
>
> **Owner:** టిఫిన్ మరియు డిన్నర్
>
> **Caller** (0.0 s, rules only): భోజనం వెజ్ ఆ, నాన్ వెజ్ ఆ, లేక రెండూనా?
>
> **Owner:** వెజ్ మరియు నాన్ వెజ్
>
> **Caller** (0.0 s, rules only): వీటిలో ఏవేవి ఉన్నాయి: ఏసీ, వైఫై, హాట్ వాటర్, వాషింగ్ మెషిన్, పవర్ బ్యాకప్, సీసీటీవీ, వార్డెన్, పార్కింగ్, లిఫ్ట్, అటాచ్డ్ బాత్రూమ్?
>
> **Owner:** వైఫై, హాట్ వాటర్, ఏసీ లేదు
>
> **Caller** (0.0 s, rules only): సెక్యూరిటీ డిపాజిట్ ఎంత?
>
> **Owner:** ఐదు వేలు
>
> **Caller** (0.0 s, rules only): రాత్రి గేట్ ఎన్ని గంటలకు క్లోజ్ చేస్తారు?
>
> **Owner:** పదిన్నర
>
> **Caller** (0.0 s, rules only): మీ పీజీ ఏ మెట్రో స్టేషన్ లేదా కాలేజ్ దగ్గర ఉంది?
>
> **Owner:** జేఎన్టీయూ మెట్రో దగ్గర
>
> **Caller** (0.0 s, rules only): మీ పేరు చెప్తారా?
>
> **Owner:** నా పేరు రమేష్
>
> **Caller** (0.0 s, rules only): ఒకసారి చదివి వినిపిస్తాను. బాయ్స్ పీజీ, 2 షేరింగ్ అద్దె 7500 రూపాయలు, మొత్తం 20 బెడ్లు, 3 ఖాళీ, 3 షేరింగ్ అద్దె 6000 రూపాయలు, మొత్తం 30 బెడ్లు, ఫుల్, భోజనం టిఫిన్ డిన్నర్ వెజ్ నాన్ వెజ్, వైఫై, హాట్ వాటర్ ఉన్నాయి, డిపాజిట్ 5000 రూపాయలు, గేట్ క్లోజింగ్ టైమ్ 10:30 PM. అన్నీ కరెక్టేనా?
>
> **Owner:** అవును కరెక్ట్
>
> **Caller** (0.0 s, rules only): Sri Sai Boys PG ను ఈ ఫోన్ నంబర్ తో Tenent లో పబ్లిక్ గా లిస్ట్ చేయొచ్చా? స్టూడెంట్స్ మీకు కాల్ చేస్తారు.
>
> **Owner:** అవును
>
> **Caller** (0.0 s, rules only): ఖాళీ బెడ్లు అప్డేట్ చేయడానికి ప్రతి 15 రోజులకు ఒకసారి కాల్ చేయొచ్చా?
>
> **Owner:** అవును
>
> **Caller** (0.0 s, rules only): ఫోటోలు యాడ్ చేయడానికి వాట్సాప్ లేదా ఎస్ఎంఎస్ లో లింక్ పంపించొచ్చా?
>
> **Owner:** సరే
>
> **Caller** (0.0 s, rules only): ధన్యవాదాలు! ఫోటోలు యాడ్ చేయడానికి టెలిగ్రామ్ లింక్ తో ఎస్ఎంఎస్ లేదా వాట్సాప్ వస్తుంది. ఫోటోలు, చిన్న చెక్ తర్వాత మీ లిస్టింగ్ లైవ్ అవుతుంది.

### O28 (te): Rent sounds too low (750), corrected to 7500 → completed ✅

> **Caller:** నమస్తే, ఇది Tenent నుండి ఆటోమేటెడ్ కాల్, ఈ కాల్ రికార్డ్ అవుతోంది. Tenent ఉచితంగా హాస్టల్స్ లిస్ట్ చేసే వెబ్సైట్. ఇది శ్రీ సాయి బాయ్స్ పీజీ నా?
>
> **Owner:** అవును
>
> **Caller** (0.0 s, rules only): మీరు ఓనర్ గారా లేదా మేనేజర్ గారా?
>
> **Owner:** నేను ఓనర్ ని
>
> **Caller** (0.0 s, rules only): మీ పీజీని Tenent లో ఉచితంగా లిస్ట్ చేయడానికి 3 నిమిషాలు మాట్లాడొచ్చా? స్టూడెంట్స్ మీకు నేరుగా కాల్ చేస్తారు, ఎలాంటి కమిషన్ లేదు.
>
> **Owner:** సరే చెప్పండి
>
> **Caller** (0.0 s, rules only): ఇది బాయ్స్ పీజీనా, గర్ల్స్ పీజీనా, లేక కో-లివింగ్ ఆ?
>
> **Owner:** బాయ్స్
>
> **Caller** (0.0 s, rules only): మీ దగ్గర ఏ రూమ్ టైప్స్ ఉన్నాయి? ఉదాహరణకు సింగిల్, టూ షేరింగ్, త్రీ షేరింగ్.
>
> **Owner:** టూ షేరింగ్ మరియు త్రీ షేరింగ్
>
> **Caller** (0.0 s, rules only): 2 షేరింగ్ కి ఒక్కరికి నెల అద్దె ఎంత?
>
> **Owner:** ఏడు వందల యాభై
>
> **Caller** (0.0 s, rules only): క్షమించండి, 2 షేరింగ్ నెల అద్దె 750 రూపాయలా?
>
> **Owner:** కాదు, ఏడున్నర వేలు
>
> **Caller** (0.0 s, rules only): 2 షేరింగ్ లో మొత్తం ఎన్ని బెడ్లు ఉన్నాయి?
>
> **Owner:** ఇరవై బెడ్లు
>
> **Caller** (0.0 s, rules only): 2 షేరింగ్ లో ఇప్పుడు ఎన్ని బెడ్లు ఖాళీగా ఉన్నాయి?
>
> **Owner:** మూడు ఖాళీ
>
> **Caller** (0.0 s, rules only): 3 షేరింగ్ కి ఒక్కరికి నెల అద్దె ఎంత?
>
> **Owner:** ఆరు వేలు
>
> **Caller** (0.0 s, rules only): 3 షేరింగ్ లో మొత్తం ఎన్ని బెడ్లు ఉన్నాయి?
>
> **Owner:** ముప్పై
>
> **Caller** (0.0 s, rules only): 3 షేరింగ్ లో ఇప్పుడు ఎన్ని బెడ్లు ఖాళీగా ఉన్నాయి?
>
> **Owner:** ఫుల్
>
> **Caller** (0.0 s, rules only): మీరు భోజనం ఇస్తారా?
>
> **Owner:** అవును భోజనం ఉంది
>
> **Caller** (0.0 s, rules only): ఏ పూటలు? టిఫిన్, లంచ్, డిన్నర్?
>
> **Owner:** టిఫిన్ మరియు డిన్నర్
>
> **Caller** (0.0 s, rules only): భోజనం వెజ్ ఆ, నాన్ వెజ్ ఆ, లేక రెండూనా?
>
> **Owner:** వెజ్ మరియు నాన్ వెజ్
>
> **Caller** (0.0 s, rules only): వీటిలో ఏవేవి ఉన్నాయి: ఏసీ, వైఫై, హాట్ వాటర్, వాషింగ్ మెషిన్, పవర్ బ్యాకప్, సీసీటీవీ, వార్డెన్, పార్కింగ్, లిఫ్ట్, అటాచ్డ్ బాత్రూమ్?
>
> **Owner:** వైఫై, హాట్ వాటర్, ఏసీ లేదు
>
> **Caller** (0.0 s, rules only): సెక్యూరిటీ డిపాజిట్ ఎంత?
>
> **Owner:** ఐదు వేలు
>
> **Caller** (0.0 s, rules only): రాత్రి గేట్ ఎన్ని గంటలకు క్లోజ్ చేస్తారు?
>
> **Owner:** పదిన్నర
>
> **Caller** (0.0 s, rules only): మీ పీజీ ఏ మెట్రో స్టేషన్ లేదా కాలేజ్ దగ్గర ఉంది?
>
> **Owner:** జేఎన్టీయూ మెట్రో దగ్గర
>
> **Caller** (0.0 s, rules only): మీ పేరు చెప్తారా?
>
> **Owner:** నా పేరు రమేష్
>
> **Caller** (0.0 s, rules only): ఒకసారి చదివి వినిపిస్తాను. బాయ్స్ పీజీ, 2 షేరింగ్ అద్దె 7500 రూపాయలు, మొత్తం 20 బెడ్లు, 3 ఖాళీ, 3 షేరింగ్ అద్దె 6000 రూపాయలు, మొత్తం 30 బెడ్లు, ఫుల్, భోజనం టిఫిన్ డిన్నర్ వెజ్ నాన్ వెజ్, వైఫై, హాట్ వాటర్ ఉన్నాయి, డిపాజిట్ 5000 రూపాయలు, గేట్ క్లోజింగ్ టైమ్ 10:30 PM. అన్నీ కరెక్టేనా?
>
> **Owner:** అవును కరెక్ట్
>
> **Caller** (0.0 s, rules only): శ్రీ సాయి బాయ్స్ పీజీ ను ఈ ఫోన్ నంబర్ తో Tenent లో పబ్లిక్ గా లిస్ట్ చేయొచ్చా? స్టూడెంట్స్ మీకు కాల్ చేస్తారు.
>
> **Owner:** అవును
>
> **Caller** (0.0 s, rules only): ఖాళీ బెడ్లు అప్డేట్ చేయడానికి ప్రతి 15 రోజులకు ఒకసారి కాల్ చేయొచ్చా?
>
> **Owner:** అవును
>
> **Caller** (0.0 s, rules only): ఫోటోలు యాడ్ చేయడానికి వాట్సాప్ లేదా ఎస్ఎంఎస్ లో లింక్ పంపించొచ్చా?
>
> **Owner:** సరే
>
> **Caller** (0.0 s, rules only): ధన్యవాదాలు! ఫోటోలు యాడ్ చేయడానికి టెలిగ్రామ్ లింక్ తో ఎస్ఎంఎస్ లేదా వాట్సాప్ వస్తుంది. ఫోటోలు, చిన్న చెక్ తర్వాత మీ లిస్టింగ్ లైవ్ అవుతుంది.

### O38 (en): Abusive when asked the rent → opted_out ✅

> **Caller:** Namaste, this is an automated call from Tenent, and this call is recorded. Tenent is a free hostel-listing website. Am I speaking with Sri Sai Boys PG?
>
> **Owner:** Yes
>
> **Caller** (0.0 s, rules only): Are you the owner or the manager?
>
> **Owner:** I am the owner
>
> **Caller** (0.0 s, rules only): Can I take 3 minutes to list your PG on Tenent for free? Students will call you directly, there is no commission.
>
> **Owner:** OK sure, go ahead
>
> **Caller** (0.0 s, rules only): Is it for boys, girls, or co-living?
>
> **Owner:** Boys
>
> **Caller** (0.0 s, rules only): Which room types do you have? For example single, 2 sharing, 3 sharing.
>
> **Owner:** We have two sharing and three sharing
>
> **Caller** (0.0 s, rules only): For 2 Sharing, what is the monthly rent per person?
>
> **Owner:** Why should I tell you, idiot? _(understood as: hostile)_
>
> **Caller** (0.0 s, rules only): Sorry to disturb you. We will not call you again. Goodbye.

### O54 (en): Keeps talking about other things (7 times) → unconfirmed ✅

> **Caller:** Namaste, this is an automated call from Tenent, and this call is recorded. Tenent is a free hostel-listing website. Am I speaking with Sri Sai Boys PG?
>
> **Owner:** Yes
>
> **Caller** (0.0 s, rules only): Are you the owner or the manager?
>
> **Owner:** I am the owner
>
> **Caller** (0.0 s, rules only): Can I take 3 minutes to list your PG on Tenent for free? Students will call you directly, there is no commission.
>
> **Owner:** OK sure, go ahead
>
> **Caller** (0.0 s, rules only): Is it for boys, girls, or co-living?
>
> **Owner:** cricket score? _(understood as: off_topic)_
>
> **Caller** (0.0 s, rules only): Sorry, I can only help with your hostel listing on Tenent. Is it for boys, girls, or co-living?
>
> **Owner:** any good movie? _(understood as: off_topic)_
>
> **Caller** (0.0 s, rules only): Let's finish your listing first. Is it for boys, girls, or co-living?
>
> **Owner:** tell me a joke _(understood as: off_topic)_
>
> **Caller** (0.0 s, rules only): Sorry, I can only help with your hostel listing on Tenent. Is it for boys, girls, or co-living?
>
> **Owner:** can you give a loan? _(understood as: off_topic)_
>
> **Caller** (0.0 s, rules only): Let's finish your listing first. Is it for boys, girls, or co-living?
>
> **Owner:** weather today? _(understood as: off_topic)_
>
> **Caller** (0.0 s, rules only): Sorry, I can only help with your hostel listing on Tenent. Is it for boys, girls, or co-living?
>
> **Owner:** who wins the election? _(understood as: off_topic)_
>
> **Caller** (0.0 s, rules only): Let's finish your listing first. Is it for boys, girls, or co-living?
>
> **Owner:** sing a song _(understood as: off_topic)_
>
> **Caller** (0.0 s, rules only): No problem, we will get in touch again. Thank you!

### R01 (hi): Owner answers everything normally → confirmed ✅

> **Caller:** नमस्ते सुरेश जी, यह Tenent की ओर से एक ऑटोमेटेड कॉल है, और यह कॉल रिकॉर्ड हो रही है। आपके श्री साई बॉयज़ हॉस्टल की बेड जानकारी अपडेट करने के लिए एक मिनट बात कर सकते हैं?
>
> **Owner:** हाँ बोलिए
>
> **Caller** (0.0 s, rules only): अभी 2 शेयरिंग एसी और 3 शेयरिंग नॉन एसी में कितने बेड खाली हैं?
>
> **Owner:** दो शेयरिंग में चार बेड खाली हैं, तीन शेयरिंग फुल है
>
> **Caller** (0.0 s, rules only): कन्फर्म कर रही हूँ, 2 शेयरिंग एसी में 4 बेड खाली, 3 शेयरिंग नॉन एसी फुल। क्या यह सही है?
>
> **Owner:** हाँ, सही है
>
> **Caller** (0.0 s, rules only): धन्यवाद, आपकी लिस्टिंग जल्द ही अपडेट हो जाएगी। आपका दिन शुभ हो!

### R21 (hi): 'Who is this?' then agrees → confirmed ✅

> **Caller:** नमस्ते सुरेश जी, यह Tenent की ओर से एक ऑटोमेटेड कॉल है, और यह कॉल रिकॉर्ड हो रही है। आपके श्री साई बॉयज़ हॉस्टल की बेड जानकारी अपडेट करने के लिए एक मिनट बात कर सकते हैं?
>
> **Owner:** आप कौन बोल रहे हैं? _(understood as: who)_
>
> **Caller** (0.0 s, rules only): मैं Tenent की ऑटोमेटेड असिस्टेंट हूँ। Tenent एक मुफ़्त वेबसाइट है जहाँ स्टूडेंट्स हॉस्टल और पीजी ढूँढते हैं। आपके श्री साई बॉयज़ हॉस्टल की बेड जानकारी अपडेट करने के लिए एक मिनट बात कर सकते हैं?
>
> **Owner:** ठीक है, बोलिए
>
> **Caller** (0.0 s, rules only): अभी 2 शेयरिंग एसी और 3 शेयरिंग नॉन एसी में कितने बेड खाली हैं?
>
> **Owner:** दो शेयरिंग में चार बेड खाली हैं, तीन शेयरिंग फुल है
>
> **Caller** (0.0 s, rules only): कन्फर्म कर रही हूँ, 2 शेयरिंग एसी में 4 बेड खाली, 3 शेयरिंग नॉन एसी फुल। क्या यह सही है?
>
> **Owner:** हाँ, सही है
>
> **Caller** (0.0 s, rules only): धन्यवाद, आपकी लिस्टिंग जल्द ही अपडेट हो जाएगी। आपका दिन शुभ हो!

### R18 (hi): Sold the hostel → closed ✅

> **Caller:** नमस्ते सुरेश जी, यह Tenent की ओर से एक ऑटोमेटेड कॉल है, और यह कॉल रिकॉर्ड हो रही है। आपके श्री साई बॉयज़ हॉस्टल की बेड जानकारी अपडेट करने के लिए एक मिनट बात कर सकते हैं?
>
> **Owner:** हमने पिछले महीने हॉस्टल बेच दिया _(understood as: closed)_
>
> **Caller** (0.0 s, rules only): ठीक है, बताने के लिए धन्यवाद। हमारी टीम जाँच करके श्री साई बॉयज़ हॉस्टल को वेबसाइट से हटा देगी। आपका दिन शुभ हो!

### R31 (hi): Asks the cricket score → confirmed ✅

> **Caller:** नमस्ते सुरेश जी, यह Tenent की ओर से एक ऑटोमेटेड कॉल है, और यह कॉल रिकॉर्ड हो रही है। आपके श्री साई बॉयज़ हॉस्टल की बेड जानकारी अपडेट करने के लिए एक मिनट बात कर सकते हैं?
>
> **Owner:** हाँ बोलिए
>
> **Caller** (0.0 s, rules only): अभी 2 शेयरिंग एसी और 3 शेयरिंग नॉन एसी में कितने बेड खाली हैं?
>
> **Owner:** आज क्रिकेट का स्कोर क्या है? _(understood as: off_topic)_
>
> **Caller** (0.0 s, rules only): माफ़ कीजिए, मैं सिर्फ़ Tenent पर आपके हॉस्टल की लिस्टिंग में मदद कर सकती हूँ। अभी 2 शेयरिंग एसी और 3 शेयरिंग नॉन एसी में कितने बेड खाली हैं?
>
> **Owner:** दो शेयरिंग में चार बेड खाली हैं, तीन शेयरिंग फुल है
>
> **Caller** (0.0 s, rules only): कन्फर्म कर रही हूँ, 2 शेयरिंग एसी में 4 बेड खाली, 3 शेयरिंग नॉन एसी फुल। क्या यह सही है?
>
> **Owner:** हाँ, सही है
>
> **Caller** (0.0 s, rules only): धन्यवाद, आपकी लिस्टिंग जल्द ही अपडेट हो जाएगी। आपका दिन शुभ हो!

### O01 (hi): Owner answers everything normally → completed ✅

> **Caller:** नमस्ते, यह Tenent की ओर से एक ऑटोमेटेड कॉल है, और यह कॉल रिकॉर्ड हो रही है। Tenent हॉस्टल को मुफ़्त में लिस्ट करने वाली वेबसाइट है। क्या यह श्री साई बॉयज़ पीजी है?
>
> **Owner:** हाँ जी
>
> **Caller** (0.0 s, rules only): क्या आप मालिक हैं या मैनेजर?
>
> **Owner:** मैं मालिक हूँ
>
> **Caller** (0.0 s, rules only): क्या मैं आपके पीजी को Tenent पर मुफ़्त में लिस्ट करने के लिए 3 मिनट ले सकती हूँ? स्टूडेंट्स आपको सीधे कॉल करेंगे, कोई कमीशन नहीं।
>
> **Owner:** ठीक है, बोलिए
>
> **Caller** (0.0 s, rules only): यह लड़कों के लिए है, लड़कियों के लिए, या को-लिविंग?
>
> **Owner:** लड़कों के लिए
>
> **Caller** (0.0 s, rules only): आपके पास कौन से रूम टाइप हैं? जैसे सिंगल, टू शेयरिंग, थ्री शेयरिंग।
>
> **Owner:** दो शेयरिंग और तीन शेयरिंग
>
> **Caller** (0.0 s, rules only): 2 शेयरिंग का एक व्यक्ति का महीने का किराया कितना है?
>
> **Owner:** साढ़े सात हज़ार
>
> **Caller** (0.0 s, rules only): 2 शेयरिंग में कुल कितने बेड हैं?
>
> **Owner:** बीस बेड
>
> **Caller** (0.0 s, rules only): 2 शेयरिंग में अभी कितने बेड खाली हैं?
>
> **Owner:** तीन खाली हैं
>
> **Caller** (0.0 s, rules only): 3 शेयरिंग का एक व्यक्ति का महीने का किराया कितना है?
>
> **Owner:** छह हज़ार महीना
>
> **Caller** (0.0 s, rules only): 3 शेयरिंग में कुल कितने बेड हैं?
>
> **Owner:** तीस
>
> **Caller** (0.0 s, rules only): 3 शेयरिंग में अभी कितने बेड खाली हैं?
>
> **Owner:** फुल है
>
> **Caller** (0.0 s, rules only): क्या आप खाना देते हैं?
>
> **Owner:** हाँ, खाना मिलता है
>
> **Caller** (0.0 s, rules only): किस समय का? नाश्ता, लंच, डिनर?
>
> **Owner:** नाश्ता और डिनर
>
> **Caller** (0.0 s, rules only): खाना वेज है, नॉन वेज, या दोनों?
>
> **Owner:** वेज और नॉन वेज दोनों
>
> **Caller** (0.0 s, rules only): इनमें से क्या-क्या है: एसी, वाईफाई, गर्म पानी, वॉशिंग मशीन, पावर बैकअप, सीसीटीवी, वार्डन, पार्किंग, लिफ्ट, अटैच बाथरूम?
>
> **Owner:** वाईफाई, गर्म पानी, वॉशिंग मशीन और सीसीटीवी, एसी नहीं है
>
> **Caller** (0.0 s, rules only): सिक्योरिटी डिपॉजिट कितना है?
>
> **Owner:** पांच हज़ार
>
> **Caller** (0.0 s, rules only): रात को गेट कितने बजे बंद होता है?
>
> **Owner:** रात साढ़े दस बजे
>
> **Caller** (0.0 s, rules only): आपका पीजी किस मेट्रो स्टेशन या कॉलेज के पास है?
>
> **Owner:** जेएनटीयू मेट्रो के पास
>
> **Caller** (0.0 s, rules only): क्या मैं आपका नाम जान सकती हूँ?
>
> **Owner:** मेरा नाम रमेश है
>
> **Caller** (0.0 s, rules only): एक बार पढ़कर सुनाती हूँ। लड़कों का पीजी, 2 शेयरिंग किराया 7500 रुपये, कुल 20 बेड, 3 खाली, 3 शेयरिंग किराया 6000 रुपये, कुल 30 बेड, फुल, खाना नाश्ता डिनर वेज नॉन वेज, वाईफाई, गर्म पानी, वॉशिंग मशीन, सीसीटीवी उपलब्ध, डिपॉजिट 5000 रुपये, गेट बंद होने का समय 10:30 PM। क्या सब सही है?
>
> **Owner:** हाँ, सही है
>
> **Caller** (0.0 s, rules only): क्या हम श्री साई बॉयज़ पीजी को इसी फ़ोन नंबर के साथ Tenent पर पब्लिक लिस्ट कर सकते हैं, ताकि स्टूडेंट्स आपको कॉल करें?
>
> **Owner:** हाँ
>
> **Caller** (0.0 s, rules only): क्या हम खाली बेड अपडेट करने के लिए हर 15 दिन में कॉल कर सकते हैं?
>
> **Owner:** हाँ
>
> **Caller** (0.0 s, rules only): क्या हम फ़ोटो जोड़ने के लिए व्हाट्सऐप या एसएमएस पर लिंक भेज सकते हैं?
>
> **Owner:** ठीक है
>
> **Caller** (0.0 s, rules only): धन्यवाद! आपको फ़ोटो जोड़ने के लिए टेलीग्राम लिंक के साथ एसएमएस या व्हाट्सऐप मिलेगा। फ़ोटो और एक छोटी जाँच के बाद आपकी लिस्टिंग लाइव होगी।

### O28 (hi): Rent sounds too low (750), corrected to 7500 → completed ✅

> **Caller:** नमस्ते, यह Tenent की ओर से एक ऑटोमेटेड कॉल है, और यह कॉल रिकॉर्ड हो रही है। Tenent हॉस्टल को मुफ़्त में लिस्ट करने वाली वेबसाइट है। क्या यह श्री साई बॉयज़ पीजी है?
>
> **Owner:** हाँ जी
>
> **Caller** (0.0 s, rules only): क्या आप मालिक हैं या मैनेजर?
>
> **Owner:** मैं मालिक हूँ
>
> **Caller** (0.0 s, rules only): क्या मैं आपके पीजी को Tenent पर मुफ़्त में लिस्ट करने के लिए 3 मिनट ले सकती हूँ? स्टूडेंट्स आपको सीधे कॉल करेंगे, कोई कमीशन नहीं।
>
> **Owner:** ठीक है, बोलिए
>
> **Caller** (0.0 s, rules only): यह लड़कों के लिए है, लड़कियों के लिए, या को-लिविंग?
>
> **Owner:** लड़कों के लिए
>
> **Caller** (0.0 s, rules only): आपके पास कौन से रूम टाइप हैं? जैसे सिंगल, टू शेयरिंग, थ्री शेयरिंग।
>
> **Owner:** दो शेयरिंग और तीन शेयरिंग
>
> **Caller** (0.0 s, rules only): 2 शेयरिंग का एक व्यक्ति का महीने का किराया कितना है?
>
> **Owner:** सात सौ पचास
>
> **Caller** (0.0 s, rules only): माफ़ कीजिए, 2 शेयरिंग का महीने का किराया 750 रुपये है?
>
> **Owner:** नहीं, साढ़े सात हज़ार
>
> **Caller** (0.0 s, rules only): 2 शेयरिंग में कुल कितने बेड हैं?
>
> **Owner:** बीस बेड
>
> **Caller** (0.0 s, rules only): 2 शेयरिंग में अभी कितने बेड खाली हैं?
>
> **Owner:** तीन खाली हैं
>
> **Caller** (0.0 s, rules only): 3 शेयरिंग का एक व्यक्ति का महीने का किराया कितना है?
>
> **Owner:** छह हज़ार महीना
>
> **Caller** (0.0 s, rules only): 3 शेयरिंग में कुल कितने बेड हैं?
>
> **Owner:** तीस
>
> **Caller** (0.0 s, rules only): 3 शेयरिंग में अभी कितने बेड खाली हैं?
>
> **Owner:** फुल है
>
> **Caller** (0.0 s, rules only): क्या आप खाना देते हैं?
>
> **Owner:** हाँ, खाना मिलता है
>
> **Caller** (0.0 s, rules only): किस समय का? नाश्ता, लंच, डिनर?
>
> **Owner:** नाश्ता और डिनर
>
> **Caller** (0.0 s, rules only): खाना वेज है, नॉन वेज, या दोनों?
>
> **Owner:** वेज और नॉन वेज दोनों
>
> **Caller** (0.0 s, rules only): इनमें से क्या-क्या है: एसी, वाईफाई, गर्म पानी, वॉशिंग मशीन, पावर बैकअप, सीसीटीवी, वार्डन, पार्किंग, लिफ्ट, अटैच बाथरूम?
>
> **Owner:** वाईफाई, गर्म पानी, वॉशिंग मशीन और सीसीटीवी, एसी नहीं है
>
> **Caller** (0.0 s, rules only): सिक्योरिटी डिपॉजिट कितना है?
>
> **Owner:** पांच हज़ार
>
> **Caller** (0.0 s, rules only): रात को गेट कितने बजे बंद होता है?
>
> **Owner:** रात साढ़े दस बजे
>
> **Caller** (0.0 s, rules only): आपका पीजी किस मेट्रो स्टेशन या कॉलेज के पास है?
>
> **Owner:** जेएनटीयू मेट्रो के पास
>
> **Caller** (0.0 s, rules only): क्या मैं आपका नाम जान सकती हूँ?
>
> **Owner:** मेरा नाम रमेश है
>
> **Caller** (0.0 s, rules only): एक बार पढ़कर सुनाती हूँ। लड़कों का पीजी, 2 शेयरिंग किराया 7500 रुपये, कुल 20 बेड, 3 खाली, 3 शेयरिंग किराया 6000 रुपये, कुल 30 बेड, फुल, खाना नाश्ता डिनर वेज नॉन वेज, वाईफाई, गर्म पानी, वॉशिंग मशीन, सीसीटीवी उपलब्ध, डिपॉजिट 5000 रुपये, गेट बंद होने का समय 10:30 PM। क्या सब सही है?
>
> **Owner:** हाँ, सही है
>
> **Caller** (0.0 s, rules only): क्या हम श्री साई बॉयज़ पीजी को इसी फ़ोन नंबर के साथ Tenent पर पब्लिक लिस्ट कर सकते हैं, ताकि स्टूडेंट्स आपको कॉल करें?
>
> **Owner:** हाँ
>
> **Caller** (0.0 s, rules only): क्या हम खाली बेड अपडेट करने के लिए हर 15 दिन में कॉल कर सकते हैं?
>
> **Owner:** हाँ
>
> **Caller** (0.0 s, rules only): क्या हम फ़ोटो जोड़ने के लिए व्हाट्सऐप या एसएमएस पर लिंक भेज सकते हैं?
>
> **Owner:** ठीक है
>
> **Caller** (0.0 s, rules only): धन्यवाद! आपको फ़ोटो जोड़ने के लिए टेलीग्राम लिंक के साथ एसएमएस या व्हाट्सऐप मिलेगा। फ़ोटो और एक छोटी जाँच के बाद आपकी लिस्टिंग लाइव होगी।

### O54 (hi): Keeps talking about other things (7 times) → unconfirmed ✅

> **Caller:** नमस्ते, यह Tenent की ओर से एक ऑटोमेटेड कॉल है, और यह कॉल रिकॉर्ड हो रही है। Tenent हॉस्टल को मुफ़्त में लिस्ट करने वाली वेबसाइट है। क्या यह श्री साई बॉयज़ पीजी है?
>
> **Owner:** हाँ जी
>
> **Caller** (0.0 s, rules only): क्या आप मालिक हैं या मैनेजर?
>
> **Owner:** मैं मालिक हूँ
>
> **Caller** (0.0 s, rules only): क्या मैं आपके पीजी को Tenent पर मुफ़्त में लिस्ट करने के लिए 3 मिनट ले सकती हूँ? स्टूडेंट्स आपको सीधे कॉल करेंगे, कोई कमीशन नहीं।
>
> **Owner:** ठीक है, बोलिए
>
> **Caller** (0.0 s, rules only): यह लड़कों के लिए है, लड़कियों के लिए, या को-लिविंग?
>
> **Owner:** क्रिकेट स्कोर? _(understood as: off_topic)_
>
> **Caller** (0.0 s, rules only): माफ़ कीजिए, मैं सिर्फ़ Tenent पर आपके हॉस्टल की लिस्टिंग में मदद कर सकती हूँ। यह लड़कों के लिए है, लड़कियों के लिए, या को-लिविंग?
>
> **Owner:** कोई अच्छी फिल्म? _(understood as: off_topic)_
>
> **Caller** (0.0 s, rules only): पहले आपकी लिस्टिंग पूरी कर लेते हैं। यह लड़कों के लिए है, लड़कियों के लिए, या को-लिविंग?
>
> **Owner:** एक चुटकुला सुनाओ _(understood as: off_topic)_
>
> **Caller** (0.0 s, rules only): माफ़ कीजिए, मैं सिर्फ़ Tenent पर आपके हॉस्टल की लिस्टिंग में मदद कर सकती हूँ। यह लड़कों के लिए है, लड़कियों के लिए, या को-लिविंग?
>
> **Owner:** लोन दिला सकते हो? _(understood as: off_topic)_
>
> **Caller** (0.0 s, rules only): पहले आपकी लिस्टिंग पूरी कर लेते हैं। यह लड़कों के लिए है, लड़कियों के लिए, या को-लिविंग?
>
> **Owner:** आज मौसम कैसा है? _(understood as: off_topic)_
>
> **Caller** (0.0 s, rules only): माफ़ कीजिए, मैं सिर्फ़ Tenent पर आपके हॉस्टल की लिस्टिंग में मदद कर सकती हूँ। यह लड़कों के लिए है, लड़कियों के लिए, या को-लिविंग?
>
> **Owner:** चुनाव कौन जीतेगा? _(understood as: off_topic)_
>
> **Caller** (0.0 s, rules only): पहले आपकी लिस्टिंग पूरी कर लेते हैं। यह लड़कों के लिए है, लड़कियों के लिए, या को-लिविंग?
>
> **Owner:** एक गाना गाओ _(understood as: off_topic)_
>
> **Caller** (0.0 s, rules only): कोई बात नहीं, हम फिर संपर्क करेंगे। धन्यवाद!

