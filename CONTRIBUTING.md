# Contributing

## Suggest an opportunity

Open an issue with the **Add an opportunity** form. It goes in when:

- it is free to apply and to take part: no application fee, ticket or tuition;
- the link is the organizer's official page;
- the deadline has not passed.

The list is generated, so please do not edit `README.md`, `deadlines.ics` or `data/opportunities.json` by hand: the next daily build overwrites them. Accepted suggestions are added to the source catalogue and show up in the next build.

## Report a problem

Wrong deadline, dead link or a program that turned out to charge a fee: open an issue with the link and what is wrong.

## Change the generator

The generator is `scripts/build.py` (Python standard library only). Run the tests before a pull request:

```bash
python3 -m unittest discover -s tests
```
