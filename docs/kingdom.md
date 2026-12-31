# Play the valley

Open **My kingdom** from the tablet home or a lesson result. You start
with five Dragon Embers. Restore the garden, plant some free berries and
choose a name for your dragon at the nest. You don't need to buy the nest
to welcome the dragon. To find a fox, an owl or a turtle, restore its home
and send the ranger to look for it. A found friend can wait until you have
time to pick a name.

## What happens after a lesson?

Every distinct completed lesson moves the valley forward one chapter,
including lessons that earn no Embers at the daily cap. Taking a break,
waiting, or retrying a request does not move it forward. The tablet home
shows what is due after the next lesson. The result separates the Embers
earned in that lesson from what is now in the treasury and links to the
places with news. Crops or trips from earlier lessons are marked as waiting,
not as rewards from this lesson. **Finish for today** is always available.

- **Garden:** Grow free berries in one lesson. Pick them, feed a friend
  and plant again. The lab unlocks glow seeds. They take two lessons and
  you can use the harvest to make a permanent garden light.
- **Lab:** Study one idea at a time. Glow plants take two lessons and
  inventions take one. Discoveries unlock new things automatically.
- **Waldhütte / ranger lodge:** A first search sets out from the animal's
  home, without a lodge. With the lodge, send the ranger on outings for
  keepsakes. Collect the result to free the ranger for another trip.
- **Workshop:** Decorate a restored place and preview how it will look.
  Add structure with an upgrade or change the finish without changing
  its level. Owned finishes can be switched for free.
- **Friends:** Feed berries or mill treats to help a friend grow. Give
  them a bed or a toy. Play is free, even after they reach their largest
  size. No friend leaves, shrinks or goes hungry while you are away.

The map shows when something is growing, on the trail or ready. Open a
place to see what it unlocks and what it costs before you confirm. The
place stays open after restoration so you can try its first activity.
An earlier balance, restoration or companion survives the move to the
valley. You can give a returning companion a name without losing growth.
The map uses the original locally stored landscape and WebP paintings.
Inline drawings give the lodge, lab and workshop their own shapes, with
roofing and timber cropped from the mill, copper from the sanctuary,
and stone from the castle. Foliage and rubble come from the treehouse,
garden and castle. No image service is called while a child plays.

## How is progress saved?

The tablet validates the response from `GET /api/v1/kid/kingdom/valley`
for the signed-in child. It reads again on lesson completion and return
to the map. A purchase or project sends the exact offer and a request
key to the same route. The service checks ownership, prerequisites,
price and which project the offer belongs to. It writes the change
and any debit together. If the reply is lost, the tablet can send
the same action again without charging twice. If a choice is stale,
it shows the updated choices and lets the child choose again.

The server commits the final graded answer and lesson earnings together.
Main lessons earn a base of ten Embers, with a possible bonus. Side lessons
share a daily sequence of five, three, then one. The daily cap is forty;
spending does not reopen it. The valley's clock is the committed lesson
count. It is not tied to calendar time, and projects do not create Embers.

For prices, valid commands and recovery cases, see the [saved valley
contract](kingdom-api.md). The [first-week example](kingdom-game.md) shows
how to start several activities with ordinary lesson earnings. The
[private pilot guide](verification/kingdom-pilot.md) separates reproducible
checks from what still needs family observation.

## What does verification cover?

`knowdom e2e --flow F-013` includes a real paired tablet journey with
PostgreSQL and a synthetic child. A test clock simulates the calendar
dates; the lesson, grading, wallet and projects are real. Routed cases
use fictional responses for an unreadable reply, a break and a return.
The German phone and tablet screenshots show the map and result, not
evidence of a child's motivation. Use `knowdom test-postgres --kingdom`
for the underlying ledger, replay, migration and race checks.
