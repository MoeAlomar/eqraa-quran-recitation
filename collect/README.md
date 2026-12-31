# Collecting recordings

A small server that shows the volunteers' page and receives their recordings.

```
phone --https--> Caddy --> server.py --checks the zip--> private folder --SSH--> our PC
```

- **Caddy** gets the https certificate and renews it. Phones allow the microphone only on https.
- **`server.py`** accepts only what our page makes: the right clip names, at most 30 clips, WAV format and lengths, and a tick on the current policy. It has no address for listing or downloading recordings. `/counts` shows only how many recordings each ayah has.
- **`fetch.py`** copies the recordings to the PC over SSH, and applies deletions there too.

## Put it online

You need a server with Docker, and a domain name whose A record points to it.

1. Open ports 80 and 443. On Oracle Cloud, add both to the subnet's security list (Ingress Rules, source `0.0.0.0/0`, TCP).
2. On the server:

```
git clone https://github.com/MoeAlomar/eqraa-quran-recitation eqraa && cd eqraa
sudo mkdir -p /srv/eqraa/data && sudo chown 10001:10001 /srv/eqraa/data && sudo chmod 700 /srv/eqraa/data
echo "SITE=record.example.com" > collect/.env
sudo docker compose -f collect/compose.yaml up -d --build
```

3. Open the address on a phone, record two clips and send them. Then, on the PC:

```
python collect/fetch.py ubuntu@record.example.com
```

If your SSH key isn't in the usual place, add `--key PATH`.

To update: `git pull`, then the last command of step 2 again.

## Or on InstaBox

Its proxy adds https, so there is no Caddy. In the machine's terminal:

```
bash <(curl -fsSL https://raw.githubusercontent.com/MoeAlomar/eqraa-quran-recitation/main/collect/host.sh)
instabox-port publish 8090
```

### Its own address

InstaBox gives the page a long address and takes no domain. [`forwarder.js`](forwarder.js), a free Cloudflare Worker, puts our domain in front:

```
phone --eqraa.website--> Worker --the InstaBox address--> server.py
```

1. Add the domain to Cloudflare on the Free plan, then set the two name servers it shows at the company that sold the domain.
2. Workers & Pages: create a Worker, paste `forwarder.js`, and add the variable `SERVER` with the server's host name, without `https://`.
3. In the Worker's Domains, add the domain and its `www` name. Cloudflare makes the DNS records and the certificate.

When the server moves, change only `SERVER`. The link stays. Test: `node --test collect/test_forwarder.mjs`.

To get the recordings: `bash ~/eqraa/collect/host.sh pack`, download `recordings.tar` from the machine's Files tab, then
`python collect/fetch.py --tar recordings.tar` on the PC.

## Rules we keep

- Run `fetch.py` at least once a week. After someone deletes a recording, the page says our copy goes within a week.
- Copies of `recordings/volunteers` made anywhere else, such as backups, must follow deletions too.
- Listen before using a clip. The server checks the format, not the recitation, and anyone can open the link.
- No internet addresses are saved. The server keeps them only in memory, for an hour, to slow down spam.
- The policy says the project is charitable and never commercial. That covers any app that uses a model trained on these recordings.

## Test it on one computer

```
pip install fastapi==0.170.2 uvicorn==0.58.0 httpx
cd collect && python -m unittest
uvicorn server:app --port 8000
```

In another window: `node browser_check/test_recorder.js . http://localhost:8000/`
