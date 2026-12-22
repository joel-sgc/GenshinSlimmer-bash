#!/usr/bin/env python3
"""GenshinSlimmer v15 engine rules (7.3), Python port of GenshinSlimmer.ps1 (original by dnullptr).

Stubs cutscene videos and the UGC audio cache to 0 bytes, then updates the
game's manifests so the in-game patcher does not download them again.

Usage:  python3 genshin_slimmer.py ["/path/to/Genshin Impact game"]

Close the game and the launcher first. Standard library only.
"""

import base64
import json
import os
import re
import shutil
import ssl
import stat
import sys
import urllib.request
from fnmatch import fnmatchcase
from pathlib import Path

CONFIG = Path(__file__).resolve().parent / "path.ini"
DATA = "GenshinImpact_Data"
PERSISTENT = f"{DATA}/Persistent"

VIDEO_DIRS = [
    f"{DATA}/StreamingAssets/VideoAssets/StandaloneWindows64",
    f"{DATA}/Persistent/VideoAssets/StandaloneWindows64",
]
UGC_DIRS = [
    f"{DATA}/StreamingAssets/AudioAssets/BeyondUGC",
    f"{DATA}/Persistent/AudioAssets/BeyondUGC",
]

EMPTY_MD5 = "d41d8cd98f00b204e9800998ecf8427e"
EMPTY_HASH = "ef46db3751d8e999"

# key: (label, patterns). Matching is case-insensitive, like PowerShell's -like.
CATEGORIES = {
    "1": ("Mondstadt", "*Mengde* *MDAQ* *Venti* *WDLQ* *Ambor* *Cs_102*"),
    "2": ("Liyue", "*LiYue* *LYAQ* *LY_* *LQ10* *LQ11* *XiaoPersonal* *ShenheBattle* *YunjinOpera*"),
    "3": ("Inazuma", "*Inazuma* *DaoQi* *200803* *200806* *200919* *201104* *200211* *LQ12* *ShougunBoss* *WanYeXian*"),
    "4": ("Sumeru", "*Sumeru* *Xm_* *LQ13*"),
    "5": ("Fontaine", "*Fontaine* *LQ14*"),
    "6": ("Natlan", "*Natlan* *LQ15*"),
    "7": ("Nod-Krai", "*NodKrai* *NK_* *LQ16*"),
    "8": ("Snezhnaya 7.0-7.2", "*AQ7008* *AQ7009* *AQ7013* *AQ7017* *AQ7019* *AQ7020* *AQ7023* *AQ7025* *AQ7031* *ZD70* *ZD71* *ZD72* *AQ70_* *AQ71* *AQ72* *LQ17*"),
    "8b": ("Snezhnaya 7.3 (finish the 7.3 AQ first!)", "*AQ7033* *AQ7034* *AQ7035* *AQ7036* *AQ7037* *ZD73* *AQ73* *LQ18*"),
    "9": ("Events & Misc", "*battlePass* *ChangeWeather* *EQ* *FD_* *GY* *Memories* *Reunion* *ShieldingResources* *Backstory*"),
    "10": ("UGC Cache (BeyondUGC)", "*"),
    "11": ("Boy Traveler videos", "*Boy*.usm* *PlayerBoy*.usm*"),
    "12": ("Girl Traveler videos", "*Girl*.usm* *PlayerGirl*.usm*"),
}
# Bulk options cover everything up to 7.2 and always keep 7.3.
BULK_REGIONS = ["1", "2", "3", "4", "5", "6", "7", "8", "9"]
BULK = {"0": None, "b": "11", "g": "12"}

# RSA private key for query_cur_region (key_id=5), same as in the PowerShell script.
DISPATCH_KEY_XML = "<RSAKeyValue><Modulus>sJbFp3WcsiojjdQtVnTuvtawL2m4XxK93F6lCnFwcZqUP39txFGGlrogHMqreyawIUN7E5shtwGzigzjW8Ly5CryBJpXP3ehNTqJS7emb+9LlC19Oxa1eQuUQnatgcsd16DPH7kJ5JzN3vXnhvUyk4Qficdmm0uk7FRaNYFi7EJs4xyqFTrp3rDZ0dzBHumlIeK1om7FNt6Nyivgp+UybO7kl0NLFEeSlV4S+7ofitWQsO5xYqKAzSzz+KIRQcxJidGBlZ1JN/g5DPDpx/ztvOWYUlM7TYk6xN3focZpU0kBzAw/rn94yW9z8jpXfzk+MvWzVL/HAcPy4ySwkay0Nw==</Modulus><Exponent>AQAB</Exponent><P>19wQUISXtpnmCrEZfbyZ6IwOy8ZCVaVUtbTjVa8UyfNglzzJG3yzcXU3X35v5/HNCHaXbG2qcbQLThnHBA+obW3RDo+Q49V84Zh1fUNH0ONHHuC09kB//gHqzn/4nLf1aJ2O0NrMyrZNsZ0ZKUKQuVCqWjBOmTNUitcc8RpXZ8s=</P><Q>0W09POM/It7RoVGI+cfbbgSRmzFo9kzSp5lP7iZ81bnvUMabu2nv3OeGc3Pmdh1ZJFRw6iDM6VVbG0uz8g+f8+JT32XdqM7MJAmgfcYfTVBMiVnh330WNkeRrGWqQzB2f2Wr+0vJjU8CAAcOWDh0oNguJ1l1TSyKxqdL8FsA38U=</Q><DP>udt1AJ7psgOYmqQZ+rUlH6FYLAQsoWmVIk75XpE9KRUwmYdw8QXRy2LNpp9K4z7C9wKFJorWMsh+42Q2gzyoHHBtjEf4zPLIb8XBg3UmpKjMV73Kkiy/B4nHDr4I5YdO+iCPEy0RH4kQJFnLjEcQLT9TLgxh4G7d4B2PgdjYYTk=</DP><DQ>rdgiV2LETCvulBzcuYufqOn9/He9i4cl7p4jbathQQFBmSnkqGQ+Cn/eagQxsKaYEsJNoOxtbNu/7x6eVzeFLawYt38Vy0UuzFN5eC54WXNotTN5fk2VnKU4VYVnGrMmCobZhpbYzoZhQKiazby/g60wUtW9u7xXzqOdM/428Yk=</DQ><InverseQ>cGxDsdUW6B/B/nz9QgIhfnKrauCa8/SEVjzoHA6bdlLJNaw8Hlq2cW00ZcCGlXOXLCBBNl9Nn7rf00169TKFx2urNnEK52WKuOOPPDbDuEwAtuoarP8fx21TnF9d4E9ukmJ4ABx3oe8Y1ia/yoCCML3L4L6FbOpbu2vGi1L6zmo=</InverseQ><D>PMpalrBtVgQdoziUtvugKMA9fMT3PHt2MsO+Kx8sJ1+gg0952Sh7na3LWj4G1GlYHstdNj2kWJzUUsTnC/LLrPJ/yEfdmzKyo2FYXGGHgWcubH9QaiQCKv5qdormZhUnW9C3HOOVXUcBtCyRHKuSUqgcN1EWqIVc7CKJv3ugM1aEP5HF/IbDAmfKdllJd0tstKLP9AdA2v/5R+QpEFrG3QJ9TuY4tnGjLp80DEd0FwEk8cLKH5oO8RuLHudKdxJTwm7/jxgnwOuCVtmxcJigDlTPw0wO5oQyCg1YIVBWgRxGQRShofsGVZ3dRQVE+cNnUHgGaStWhETxrnzc6pLBqQ==</D></RSAKeyValue>"
SEEDS = {"7.3.0": "018bc9560abc707f", "7.2.0": "018bc9560abc707f", "7.0.0": "d9f572e5464f160f"}


# --- file helpers ---

def matches(name, patterns):
    name = name.lower()
    return any(fnmatchcase(name, p.lower()) for p in patterns.split())


def find_files(game, dirs, patterns, exclude=""):
    found = []
    for rel in dirs:
        folder = game / rel
        if folder.is_dir():
            found += sorted(
                f for f in folder.iterdir()
                if f.is_file() and matches(f.name, patterns) and not matches(f.name, exclude)
            )
    return found


def select(game, key):
    """Files for a menu choice."""
    if key in BULK:
        patterns = " ".join(CATEGORIES[k][1] for k in BULK_REGIONS)
        if BULK[key]:
            patterns += " " + CATEGORIES[BULK[key]][1]
        return (find_files(game, VIDEO_DIRS, patterns, CATEGORIES["8b"][1])
                + find_files(game, UGC_DIRS, "*"))
    dirs = UGC_DIRS if key == "10" else VIDEO_DIRS
    return find_files(game, dirs, CATEGORIES[key][1])


def clean_name(name):
    return name[:-4] if name.lower().endswith(".bak") else name


def make_writable(path):
    try:
        path.chmod(path.stat().st_mode | stat.S_IWUSR)
    except OSError:
        pass


def read_lines(path):
    """Lines with their original endings, so rewriting changes nothing else."""
    return path.read_bytes().decode("utf-8", "surrogateescape").splitlines(keepends=True)


def write_lines(path, lines):
    make_writable(path)
    tmp = path.with_name(path.name + ".slimmer-tmp")
    tmp.write_bytes("".join(lines).encode("utf-8", "surrogateescape"))
    tmp.replace(path)


def remote_name(line):
    m = re.search(r'"remoteName":\s*"([^"]+)"', line)
    return m.group(1) if m else None


def zeroed(line):
    line = re.sub(r'"fileSize":\s*\d+', '"fileSize": 0', line)
    line = re.sub(r'"md5":\s*"[^"]+"', f'"md5": "{EMPTY_MD5}"', line)
    return re.sub(r'"hash":\s*"[^"]+"', f'"hash": "{EMPTY_HASH}"', line)


def backup_if_pristine(path, lines):
    """Refresh the .bak while the file is unpatched; never overwrite it with a patched copy."""
    backup = path.with_name(path.name + ".bak")
    if not backup.exists() or not any(EMPTY_MD5 in l for l in lines):
        shutil.copyfile(path, backup)


def stubs(game):
    """(relative dir, file name) of every 0-byte video / UGC file."""
    return [
        (rel, clean_name(f.name))
        for rel in VIDEO_DIRS + UGC_DIRS
        for f in find_files(game, [rel], "*")
        if f.stat().st_size == 0
    ]


# --- in-game manifests ---

def manifests(game):
    root = game / PERSISTENT
    if not root.is_dir():
        return []
    return sorted(
        f for f in root.rglob("*")
        if f.is_file()
        and not f.name.lower().endswith((".bak", ".slimmer-tmp"))
        and "versions_remote" not in f.name.lower()
        and (matches(f.name, "*versions*persist* *persist*versions* *audio*versions*"))
    )


def sync_manifest(game):
    persistent = game / PERSISTENT
    # Clear partial downloads, unpatched server manifests and cache_versions_* download queues.
    stale = (list((persistent / "VideoAssets").rglob("*.tmp")) + list((persistent / "AudioAssets").rglob("*.tmp"))
             + list(persistent.glob("*versions_remote*")) + list(persistent.glob("cache_versions_*")))
    for f in stale:
        if f.is_file():
            make_writable(f)
            f.unlink()

    paths = manifests(game)
    if not paths:
        print(f"No manifest found in {persistent}\nLaunch the game once to the start door so it creates one.")
        return 0

    names = {name.lower() for _, name in stubs(game)}
    if not names:
        print("No stubbed (0 byte) files found.")
        return 0

    total = 0
    for path in paths:
        lines = read_lines(path)
        out, count = [], 0
        for line in lines:
            rn = remote_name(line)
            if rn and rn.split("/")[-1].lower() in names:
                line = zeroed(line)
                count += 1
            out.append(line)
        backup_if_pristine(path, lines)
        write_lines(path, out)
        print(f"  {path.name}: {count} entries")
        total += count

    fix_download_pref(game)
    if total == 0:
        print(f"WARNING: {len(names)} stubbed files, but no manifest entry matched them.")
    else:
        print(f"Synchronized {total} entries across {len(paths)} manifest(s).")
    return total


def restore_manifest(game, names):
    """Put back original entries for `names`, taken from the StreamingAssets manifests."""
    names = {clean_name(n).lower() for n in names}
    exact, by_name = {}, {}
    streaming = game / DATA / "StreamingAssets"
    if streaming.is_dir():
        for path in sorted(streaming.rglob("*")):
            if (path.is_file() and not path.name.lower().endswith(".bak")
                    and matches(path.name, "*versions*streaming* audio_versions*")):
                for line in read_lines(path):
                    rn = remote_name(line)
                    if rn and EMPTY_MD5 not in line:
                        exact.setdefault(rn, line.rstrip("\r\n"))
                        by_name.setdefault(rn.split("/")[-1].lower(), line.rstrip("\r\n"))

    total = 0
    for path in manifests(game):
        out, count = [], 0
        for line in read_lines(path):
            rn = remote_name(line)
            if rn and EMPTY_MD5 in line and rn.split("/")[-1].lower() in names:
                original = exact.get(rn) or by_name.get(rn.split("/")[-1].lower())
                if original:
                    line = original + line[len(line.rstrip("\r\n")):]
                    count += 1
            out.append(line)
        if count:
            write_lines(path, out)
        total += count
    return total


# --- launcher pkg_version (experimental) ---

def sync_pkg_version(game):
    path = game / "pkg_version"
    if not path.is_file():
        print(f"pkg_version not found: {path}")
        return 0
    stubbed = {f"{rel}/{name}".lower() for rel, name in stubs(game)}
    lines = read_lines(path)
    backup_if_pristine(path, lines)
    out, count = [], 0
    for line in lines:
        rn = remote_name(line)
        if rn and rn.lower() in stubbed:
            line = zeroed(line)
            count += 1
        out.append(line)
    write_lines(path, out)
    return count


def restore_pkg_version(game, names=None):
    """Revert patched entries from pkg_version.bak. names=None reverts all of them."""
    path = game / "pkg_version"
    backup = game / "pkg_version.bak"
    if not path.is_file() or not backup.is_file():
        return 0
    if names is not None:
        names = {clean_name(n).lower() for n in names}
    originals = {remote_name(l).lower(): l.rstrip("\r\n") for l in read_lines(backup) if remote_name(l)}
    out, count = [], 0
    for line in read_lines(path):
        rn = remote_name(line)
        if rn and EMPTY_MD5 in line:
            key = rn.lower()
            original = originals.get(key)
            if original and EMPTY_MD5 not in original and (names is None or key.split("/")[-1] in names):
                line = original + line[len(line.rstrip("\r\n")):]
                count += 1
        out.append(line)
    if count:
        write_lines(path, out)
    return count


# --- revisions ---

def parse_proto(buf):
    """Minimal protobuf reader: {field number: int or bytes}."""
    pos, fields = 0, {}

    def varint():
        nonlocal pos
        result = shift = 0
        while pos < len(buf):
            b = buf[pos]
            pos += 1
            result |= (b & 0x7F) << shift
            if not b & 0x80:
                break
            shift += 7
        return result

    while pos < len(buf):
        tag = varint()
        num, wire = tag >> 3, tag & 7
        if wire == 0:
            fields[num] = varint()
        elif wire == 2:
            n = varint()
            if pos + n > len(buf):
                break
            fields[num] = buf[pos:pos + n]
            pos += n
        elif wire in (1, 5):
            pos += 8 if wire == 1 else 4
        else:
            break
    return fields


def rsa_decrypt(data):
    def part(tag):
        text = re.search(f"<{tag}>([^<]+)</{tag}>", DISPATCH_KEY_XML).group(1)
        return int.from_bytes(base64.b64decode(text), "big")

    n, d = part("Modulus"), part("D")
    out = b""
    for i in range(0, len(data), 256):
        block = pow(int.from_bytes(data[i:i + 256], "big"), d, n).to_bytes(256, "big")
        if block[:2] != b"\x00\x02":
            raise ValueError("bad PKCS#1 padding")
        out += block[block.index(b"\x00", 2) + 1:]
    return out


def read_text(path, default=""):
    try:
        return path.read_text(encoding="utf-8-sig").strip() or default
    except OSError:
        return default


def ssl_context():
    """Default context; if Python has no CA bundle, fall back to the system one."""
    ctx = ssl.create_default_context()
    if ctx.cert_store_stats()["x509_ca"] == 0:
        for bundle in ("/etc/pki/tls/certs/ca-bundle.crt", "/etc/ssl/certs/ca-certificates.crt",
                       "/etc/ssl/ca-bundle.pem", "/etc/ssl/cert.pem"):
            if Path(bundle).is_file():
                return ssl.create_default_context(cafile=bundle)
    return ctx


# --- DownloadPref (7.3+): "common res exist" flag ---
# The file is: 2 byte checksum + (XOR key13 of base64(XOR key10 of JSON)). Without
# resCategoryStatusDict["0"] == 1 the game logs "Not set common res exist flag, force download"
# and fetches every file again, ignoring the stubbed manifest. Algorithm as in SlimmerLauncher v15.
KEY10 = bytes([0xea, 0xab, 0x1c, 0x32, 0x12, 0x88, 0x77, 0x61, 0x58, 0x38])
KEY13 = bytes([0xac, 0xaa, 0x13, 0x08, 0x28, 0x12, 0x69, 0xf2, 0xc6, 0x26, 0x99, 0x87, 0x82])
KEY3 = bytes([0xea, 0x32, 0x51, 0x69, 0xc8])


def xor(data, key):
    return bytes(b ^ key[i % len(key)] for i, b in enumerate(data))


def pref_checksum(body):
    return sum((b * KEY3[i % 5]) & 0xFF for i, b in enumerate(body)) & 0xFFFF


def decode_pref(raw):
    body = raw[2:]
    if pref_checksum(body) != int.from_bytes(raw[:2], "little"):
        raise ValueError("DownloadPref checksum mismatch")
    return json.loads(xor(base64.b64decode(xor(body, KEY13)), KEY10).decode("utf-8"))


def encode_pref(data):
    plain = json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    body = xor(base64.b64encode(xor(plain, KEY10)), KEY13)
    return pref_checksum(body).to_bytes(2, "little") + body


def fix_download_pref(game):
    """Set the common-res flag. Returns True if changed, False if already set / unreadable."""
    path = game / PERSISTENT / "DownloadPref"
    if not path.is_file():
        return False
    try:
        raw = path.read_bytes()
        data = decode_pref(raw)
        if encode_pref(data) != raw:
            print("DownloadPref re-encodes differently; leaving it alone.")
            return False
    except Exception as e:
        print(f"Could not read DownloadPref ({e}); leaving it alone.")
        return False
    before = json.dumps(data, sort_keys=True)
    if isinstance(data.get("resCategoryStatusDict"), dict):
        data["resCategoryStatusDict"]["0"] = 1
    data["incrementVerify"] = True
    if json.dumps(data, sort_keys=True) == before:
        return False
    shutil.copyfile(path, path.with_name("DownloadPref.bak"))
    make_writable(path)
    path.write_bytes(encode_pref(data))
    print("DownloadPref: set common-res flag (backup: DownloadPref.bak).")
    return True


def cached_revision(game):
    """R the game itself saw from the server: Persistent/cache_versions_<R> (written when it starts a download)."""
    found = [int(m.group(1)) for f in (game / PERSISTENT).glob("cache_versions_*")
             if (m := re.fullmatch(r"cache_versions_(\d+)", f.name))]
    return str(max(found)) if found else None


def promote_remote(game):
    """Use the server manifests the game already downloaded (*_versions_remote) as the new *_versions_persist."""
    persistent = game / PERSISTENT
    done = 0
    for remote, persist in (("res_versions_remote", "res_versions_persist"),
                            ("data_versions_remote", "data_versions_persist"),
                            ("silence_data_versions_remote", "silence_data_versions_persist")):
        src, dst = persistent / remote, persistent / persist
        if src.is_file() and src.stat().st_size > 0:
            if dst.exists():
                make_writable(dst)
            shutil.copyfile(src, dst)
            shutil.copyfile(src, dst.with_name(dst.name + ".bak"))
            done += 1
    return done


def fetch_live_revisions(game):
    """Return {'R','S','D','source'} from the live dispatch server, or None."""
    persistent = game / PERSISTENT
    channel = read_text(persistent / "ChannelName", "OSRELWin")
    version = read_text(persistent / "ScriptVersion")
    if not version:
        m = re.search(r"^\s*game_version\s*=\s*([0-9.]+)", read_text(game / "config.ini"), re.M)
        version = m.group(1) if m else "7.3.0"
    # SLIMMER_DISPATCH_SEED lets you supply a newer ProtoDispatchKey when the built-in seeds are rejected.
    seeds = dict.fromkeys(filter(None, [os.environ.get("SLIMMER_DISPATCH_SEED"),
                                        SEEDS.get(version, SEEDS["7.3.0"]), SEEDS["7.3.0"]]))
    hosts = (["cngfdispatch", "cnqddispatch"] if channel.startswith("CN")
             else ["oseurodispatch", "osusadispatch", "osasiadispatch"])

    for seed in seeds:
        for host in hosts:
            url = (f"https://{host}.yuanshen.com/query_cur_region?version={channel}{version}"
                   f"&lang=1&platform=3&binary=1&time=260&channel_id=1&sub_channel_id=1"
                   f"&account_type=1&dispatchSeed={seed}&key_id=5")
            try:
                request = urllib.request.Request(url, headers={"User-Agent": "GenshinSlimmer/14"})
                with urllib.request.urlopen(request, timeout=8, context=ssl_context()) as resp:
                    content = base64.b64decode(json.load(resp)["content"])
                root = parse_proto(rsa_decrypt(content))
                if 3 not in root:
                    print(f"  {host}: seed {seed} rejected for {channel}{version}")
                    continue
                props = parse_proto(root[3])
                r = parse_proto(props[22])[1]
                if r:
                    return {"R": str(r), "S": str(props.get(18, "")), "D": str(props.get(14, "")), "source": host}
            except Exception as e:
                print(f"  {host}: {e!r}")
    return None


# --- menu actions ---

def ask(prompt):
    return input(f"{prompt} ").strip()


def gb(files):
    return sum(f.stat().st_size for f in files) / 1024**3


def delete_and_restore(game, files):
    """Delete stubs so the game re-downloads them. Files with real content are left alone."""
    targets = [f for f in files if f.stat().st_size == 0]
    if not targets:
        print("No stubs to delete.")
        return
    if ask(f"Delete {len(targets)} stubs? The game will re-download them. (y/N)").lower() != "y":
        return
    for f in targets:
        make_writable(f)
        f.unlink()
    names = [f.name for f in targets]
    print(f"Deleted {len(targets)} stubs.")
    print(f"Restored {restore_manifest(game, names)} manifest entries.")
    print(f"Restored {restore_pkg_version(game, names)} pkg_version entries.")


def missing_videos(game):
    """Videos the manifest lists but that are not on disk (the game would download these): [(name, bytes)]."""
    have = {f.name.lower() for rel in VIDEO_DIRS for f in find_files(game, [rel], "*")}
    seen, out = set(), []
    for path in manifests(game):
        if path.name != "res_versions_persist":
            continue
        for line in read_lines(path):
            rn = remote_name(line)
            size = re.search(r'"fileSize":\s*(\d+)', line)
            if rn and rn.startswith("StandaloneWindows64/") and rn.lower().endswith(".usm") and size:
                name = rn.split("/")[-1]
                if name.lower() not in have and name.lower() not in seen:
                    seen.add(name.lower())
                    out.append((name, int(size.group(1))))
    return out


def missing_ugc(game):
    """BeyondUGC audio the manifest lists but that is not on disk: [(name, bytes)]."""
    have = {f.name.lower() for f in find_files(game, UGC_DIRS, "*")}
    out = []
    for line in read_lines(game / PERSISTENT / "res_versions_persist"):
        rn = remote_name(line)
        size = re.search(r'"fileSize":\s*(\d+)', line)
        if rn and rn.startswith("BeyondUGC/") and size and rn.split("/")[-1].lower() not in have:
            out.append((rn.split("/")[-1], int(size.group(1))))
    return out


def stub_missing(game, key="0"):
    """Create 0 byte stubs for missing videos in the chosen bulk set, so the game does not download them."""
    patterns = " ".join(CATEGORIES[k][1] for k in BULK_REGIONS)
    if BULK.get(key):
        patterns += " " + CATEGORIES[BULK[key]][1]
    todo = [(n, sz) for n, sz in missing_videos(game) if matches(n, patterns) and not matches(n, CATEGORIES["8b"][1])]
    ugc = missing_ugc(game)
    print(f"{len(ugc)} missing UGC audio files ({sum(sz for _, sz in ugc) / 1024**3:.1f} GB).")
    rest = [(n, sz) for n, sz in missing_videos(game) if (n, sz) not in todo]
    print(f"{len(todo)} missing videos match ({sum(sz for _, sz in todo) / 1024**3:.1f} GB the game would download).")
    print(f"{len(rest)} other missing videos are left alone ({sum(sz for _, sz in rest) / 1024**3:.1f} GB): 7.3 AQ, other gender, uncategorised.")
    if not (todo or ugc) or ask("Create empty stub files for them? (y/N)").lower() != "y":
        return
    ugc_dir = game / UGC_DIRS[1]
    ugc_dir.mkdir(parents=True, exist_ok=True)
    for name, _ in ugc:
        (ugc_dir / name).touch()
    folder = game / VIDEO_DIRS[0]
    folder.mkdir(parents=True, exist_ok=True)
    for name, _ in todo:
        (folder / name).touch()
    print(f"Created {len(todo)} stubs.")
    sync_manifest(game)


def prepare_launch(game):
    """One-shot fix after an update or on a partial install; each step is skipped if not needed."""
    persistent = game / PERSISTENT
    cached = cached_revision(game)
    if cached and read_text(persistent / "res_revision") != cached:
        print(f"Server revision seen by the game: {cached} (local {read_text(persistent / 'res_revision', 'none')}).")
        if ask("Adopt the downloaded server manifests and this revision? (y/N)").lower() == "y":
            print(f"Adopted {promote_remote(game)} manifest(s).")
            for name in ("res_revision", "res_revision_eternal"):
                (persistent / name).write_text(cached, encoding="ascii")
    stub_missing(game, "0")
    sync_manifest(game)  # also patches the manifests and sets the DownloadPref flag
    if fix_download_pref(game) is False:
        print("DownloadPref already correct.")
    print("Done. Launch the game once; the download should now be small.")


def stub(game, key, label):
    files = select(game, key)
    if not files:
        print(f"No matching files for: {label}")
        return
    active = [f for f in files if f.stat().st_size > 0]
    print(f"\n{label}: {len(files)} files match, {len(active)} not yet stubbed")
    if not active:
        choice = ask("Already stubbed. [1] Re-sync manifest  [2] Delete & restore  [Enter] Cancel:")
        if choice == "1":
            sync_manifest(game)
        elif choice == "2":
            delete_and_restore(game, files)
        return
    print(f"Potential savings: {gb(active):.2f} GB")
    for f in active[:3]:
        print(f"  - {f.name}")
    if len(active) > 3:
        print("  ...")
    if ask("Replace these with 0 byte stubs? (y/N)").lower() != "y":
        print("Cancelled.")
        return
    done = 0
    for f in active:
        try:
            make_writable(f)
            with open(f, "wb"):
                pass
            done += 1
        except OSError as e:
            print(f"Error: {f.name}: {e}")
    print(f"Stubbed {done} files.")
    sync_manifest(game)


def scan(game):
    print()
    everything = set()
    for key, (label, _) in CATEGORIES.items():
        files = select(game, key)
        if key not in ("11", "12"):
            everything.update(files)
        size = "[STUBBED]" if files and gb(files) == 0 else f"{gb(files):.2f} GB"
        print(f"{key:>3}. {label:<42} {len(files):>4} files  {size:>10}")
    print(f"{'Total (including 7.2)':<47} {len(everything):>4} files  {gb(everything):>7.2f} GB")


def revisions(game):
    persistent = game / PERSISTENT
    if not persistent.is_dir():
        print(f"{persistent} does not exist. Launch the game once first.")
        return
    local = {n: read_text(persistent / n, "Unknown")
             for n in ("res_revision", "res_revision_eternal", "silence_revision", "data_revision")}
    print()
    for name, value in local.items():
        print(f"  {name:<22} {value}")
    print("\nQuerying the live dispatch server...")
    live = fetch_live_revisions(game)
    if live:
        print(f"  Server ({live['source']}): R={live['R']} S={live['S']} D={live['D']}")
    else:
        print("  Could not fetch. Enter the R number manually, or set SLIMMER_DISPATCH_SEED to a newer seed.")

    cached = cached_revision(game)
    if cached:
        print(f"  The game's own download cache says the server R is {cached}.")
    choice = ask("\n[1] Use server R  [2] Enter R manually  [3] Use R from game cache + adopt downloaded server manifests  [Enter] Back:")
    if choice == "3" and cached:
        print(f"Adopted {promote_remote(game)} server manifest(s) from the game's download.")
        new = cached
    elif choice == "1" and live:
        new = live["R"]
    elif choice == "2":
        new = ask("New resource revision:").lstrip("Rr")
    else:
        return
    if not new.isdigit():
        print("Revision must be a number.")
        return
    for name in ("res_revision", "res_revision_eternal"):
        path = persistent / name
        if path.exists():
            make_writable(path)
        path.write_text(new, encoding="ascii")
    print(f"Set res_revision and res_revision_eternal to {new}.")
    sync_manifest(game)


def pkg_menu(game):
    print("\nEXPERIMENTAL: registers stubs in the launcher's pkg_version so its repair/verify")
    print("may skip them. A game update rewrites the file, so run this again afterwards.")
    choice = ask("[1] Sync  [2] Revert  [Enter] Back:")
    if choice == "1":
        print(f"Registered {sync_pkg_version(game)} stubs in pkg_version.")
    elif choice == "2":
        print(f"Reverted {restore_pkg_version(game)} pkg_version entries.")


def restore_menu(game):
    files = find_files(game, VIDEO_DIRS + UGC_DIRS, "*")
    stubbed = [f for f in files if f.stat().st_size == 0]
    print(f"\n{len(stubbed)} stubbed files found.")
    if stubbed:
        delete_and_restore(game, stubbed)


def get_game_path():
    candidates = sys.argv[1:2] or ([read_text(CONFIG)] if CONFIG.exists() else [])
    while True:
        for c in candidates:
            path = Path(c.strip().strip("\"'")).expanduser()
            if c and (path / DATA).is_dir():
                path = path.resolve()
                CONFIG.write_text(str(path), encoding="utf-8")
                return path
            print(f"No {DATA} folder in: {path}")
        candidates = [ask("Path to your 'Genshin Impact game' folder:")]


def main():
    game = get_game_path()
    while True:
        print(f"\n=== GenshinSlimmer v15 ===  {game}\n")
        for key, (label, _) in CATEGORIES.items():
            print(f"{key:>3}. {label}")
        print("""
  0. STUB ALL (up to 7.2 + events + UGC)
  b. STUB ALL + Boy videos
  g. STUB ALL + Girl videos

  s. Scan sizes
  m. Sync manifest
  a. Fix everything before launch (after an update / stuck on a big download)
  x. Stub videos the install is missing (stops the big download)
  r. Revisions
  p. Launcher pkg_version (experimental)
  u. Restore (delete stubs, let the game re-download)
  q. Quit""")
        choice = ask("\nChoice:").lower()
        if choice == "q":
            return
        elif choice in CATEGORIES:
            stub(game, choice, CATEGORIES[choice][0])
        elif choice in BULK:
            extra = f" + {CATEGORIES[BULK[choice]][0]}" if BULK[choice] else ""
            stub(game, choice, "All up to 7.2 + events + UGC" + extra)
        elif choice == "s":
            scan(game)
        elif choice == "m":
            sync_manifest(game)
        elif choice == "a":
            prepare_launch(game)
        elif choice == "x":
            stub_missing(game, ask("Also stub which gender's videos? [b]oy / [g]irl / [Enter] neither:").lower())
        elif choice == "r":
            revisions(game)
        elif choice == "p":
            pkg_menu(game)
        elif choice == "u":
            restore_menu(game)
        else:
            continue
        ask("\nPress Enter to continue...")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print()
