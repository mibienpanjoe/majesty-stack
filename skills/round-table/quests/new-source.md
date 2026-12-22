# Quest. New source

Use when adding a website, feed or portal as a data source to a collector or crawler.

## Steps

1. Open `cartographer` and follow it. It covers permission (robots.txt, terms), the real HTML, pagination, item titles, history bounds and scope.
2. Configure the source and test it on fixtures.
3. Run it live once. Read the rejected items and their reasons, not only the success count.
4. When the source feeds rankings or recommendations, check its effect with `oracle`.
5. Run `excalibur run`.

## Done when

- A live run collected the expected items, and the rejections are explained.
- `excalibur` says verified.

## Report

Give the items collected, the items rejected grouped by reason, and anything the source cannot provide.
