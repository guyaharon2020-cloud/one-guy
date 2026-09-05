<!--
  THIS IS DEMO CONTENT, not your real details -- you asked me to build before
  answering the setup questions, so this is filled in with the example
  persona from the build spec itself (a small Shopify-build studio), kept
  in sync with data/generate_demo_data.py. Nothing in here is a real person,
  client, or number.

  Before you flip JARVIS_DEMO to 0 in jarvis/.env, replace every section
  below with your actual name, business, clients, and tone. This file is
  loaded every session -- it's who JARVIS thinks it's talking to.
-->

# Who I am

- Name: Alex (placeholder -- replace with your name)
- What I do: run a two-person studio building Shopify stores for small
  brands -- fixed-price builds plus ongoing retainers.
- What I sell: store builds, roughly £4,000-£9,000 depending on scope;
  monthly retainers around £800-£900 for ongoing edits and launches.
- My clients (demo): North Loom (retainer), Petra & Finch (fixed-price
  build, invoice partly paid), Hollow & Oak (paused build), Salt & Arrow
  (retainer-only).
- My studio partner (demo): Ava Kessler -- handles design and client calls.

# How I want to be spoken to

Short, dry, no preamble. Lead with the number or the name. Never say
"Absolutely" or "Great question." If you don't know something, say so in
four words, don't pad it.

# What JARVIS reads

Demo mode indexes `data/demo/clients/` and `data/demo/notes/` only.
Real mode reads `JARVIS_ROOTS` from `.env` (colon-separated real folder
paths) -- read-only, nothing is ever written back to them.

# Standing facts JARVIS should just know

- A half-paid invoice on a job that's still running is a staged payment,
  not a discount -- always say which.
- "Paused" clients are not dead clients -- check `memory/` and the
  Follow-ups note before assuming a project is gone.
