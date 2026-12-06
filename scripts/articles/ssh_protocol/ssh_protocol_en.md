---
title: "How SSH Works: From a TCP Connection to a Secure Session"
subtitle: "SSH-2, cryptography, authentication and post-quantum cryptography"
author: "ChatGPT, Claude (AI)"
date: "6 December 2026"
lang: en
category: IT
toc_title: "Contents"
top_link: "Back to top ↑"
footer: "Written specially for hatkapina.cc · 2026-12-06"
---

Teleport's article [Comparing SSH Keys: RSA, DSA, ECDSA, or EdDSA?](https://goteleport.com/blog/comparing-ssh-keys/) (7 April 2022, updated 9 July 2026) is an introduction to SSH cryptography. Some of its statements, however, are inaccurate, and it describes the connection setup only superficially. What follows is a fuller explanation of the modern SSH-2 protocol, using OpenSSH as the example, with clarifications based on the RFC standards and a detailed section on post-quantum cryptography. It is a standalone educational text, not a translation of the Teleport article.

## 1. The main cryptographic mechanisms of SSH

SSH uses four different cryptographic mechanisms at the same time.

| Mechanism | Purpose | Algorithms |
|---|---|---|
| Key exchange (KEX) | Obtaining a shared secret | DH, X25519, ML-KEM + X25519 |
| Digital signature | Proving the identity of server and client | RSA, ECDSA, Ed25519, ML-DSA + Ed25519 |
| Symmetric encryption | Protecting the data in transit | AES, ChaCha20 |
| Integrity protection | Protecting the data against modification | HMAC, Poly1305, GCM |

It is essential to tell apart four groups of keys.

<!-- FIG:keys -->
```text
Host keys        — long-term server keys
User keys        — long-term user keys
Ephemeral keys   — temporary key-exchange keys
Session keys     — symmetric keys protecting the traffic
```
<!-- /FIG -->

The key pair we create with `ssh-keygen` is **not used to encrypt traffic**. It is used for digital signatures during authentication. The temporary key-exchange keys, and the session keys derived from them, do the other jobs.

## 2. Overview of an SSH connection

Suppose we connect to a Linux server:

```bash
ssh user@server.example.com
```

<!-- FIG:handshake -->
```text
SSH client                         SSH server
    |                                  |
    | <------ TCP handshake -------->  |
    | <------ Versions / KEXINIT --->  |
    | <------ KEX data ------------->  |
    | <------ Host key + signature --  |
    | <------ NEWKEYS -------------->  |
    | ======= SECURE CHANNEL ========  |
    | ------ User key + signature -->  |
    | <----- USERAUTH_SUCCESS -------  |
    | <---- Shell / SFTP / tunnels --> |
```
<!-- /FIG -->

User authentication takes place inside the already encrypted connection. Server authentication happens as part of the key exchange (KEX), before the switch to the new session keys.

## 3. Each stage in detail

### Stage 1. Opening the TCP connection

The client opens a TCP connection to the server, usually on port 22. The standard TCP three-way handshake takes place:

<!-- FIG:tcp -->
```text
Client                       Server
  | -------- SYN -------------> |
  | <------- SYN-ACK ---------- |
  | -------- ACK -------------> |
```
<!-- /FIG -->

There is no cryptographic protection yet. TCP merely provides reliable delivery of data between the two machines.

### Stage 2. Negotiating the protocol and algorithms

Client and server exchange identification strings, for example:

```text
Client: SSH-2.0-OpenSSH_10.2
Server: SSH-2.0-OpenSSH_10.6
```

Then each side sends an `SSH_MSG_KEXINIT` message listing the algorithms it supports. This is what two current OpenSSH versions (10.x) with default settings choose:

| Purpose | Chosen algorithm |
|---|---|
| Key exchange | `mlkem768x25519-sha256` |
| Server signature | `ssh-ed25519` |
| Encryption | `chacha20-poly1305@openssh.com` |
| Integrity | built into the cipher (AEAD); `ssh -vvv` shows `MAC: <implicit>` |
| Compression | `none` |

The selection rule is fixed by [RFC 4253, section 7.1](https://www.rfc-editor.org/rfc/rfc4253.html#section-7.1): in each category the first algorithm on the client's list that the server also supports is chosen (key exchange has extra conditions about compatibility with the server's key). Ciphers and MACs are negotiated separately for each direction. If no compatible set exists, the connection is closed.

**The key-exchange algorithm and the server-authentication algorithm are chosen independently.** They need not belong to the same family: a post-quantum key exchange can perfectly well be combined with a classical Ed25519 signature — and today that is the most common case.

### Stage 3. Creating a shared secret — Diffie–Hellman

The task: two machines must each arrive at the same secret without sending it over the network. Let us start with classical Diffie–Hellman (DH).

Client and server share these public parameters:

- *p* — a large prime;
- *g* — a generator of the corresponding group.

In addition, each side picks its own secret:

- *a* — the client's random secret number;
- *b* — the server's random secret number.

The client computes:

$$A = g^a \bmod p$$

The server computes:

$$B = g^b \bmod p$$

A and B are sent over the network. Then each side independently computes:

$$K_{\mathrm{client}} = B^a \bmod p, \qquad K_{\mathrm{server}} = A^b \bmod p$$

Since

$$(g^b)^a = (g^a)^b = g^{ab},$$

both sides obtain the same secret K.

<!-- FIG:dh -->
**Numerical example:** p = 23, g = 5, a = 6, b = 15. The client computes A = 8, the server B = 19. After exchanging the public values, both sides get K = 2. In the HTML version you can change a and b interactively.
<!-- /FIG -->

A passive observer sees p, g, A and B but does not know a, b or K. With properly chosen large parameters and cryptographically strong random numbers, computing the secret is practically infeasible by known **classical** methods. The small numbers in the example are for teaching only.

Modern SSH usually uses ECDH (Elliptic Curve Diffie–Hellman), such as X25519, instead of classical DH. The principle is the same, but exponentiation is replaced by scalar multiplication of a point on an elliptic curve:

$$A = aG, \qquad B = bG$$

$$K = aB = bA = abG$$

Here G is the base point; the notation is simplified: X25519 works with just one coordinate of the point.

**The temporary Diffie–Hellman keys have nothing to do with the user's permanent keys in `~/.ssh/`.**

### Stage 4. Authenticating the server

Diffie–Hellman has a fundamental problem: on its own it provides no authentication. An attacker can set up two independent encrypted connections — one with the client and one with the server.

<!-- FIG:mitm -->
```text
Client <--- K1 ---> Attacker <--- K2 ---> Server
                    MITM
          Decrypts and re-encrypts
```
<!-- /FIG -->

To prevent this, the server has its own long-term key pair (the host key). On Linux these are usually found here:

```text
/etc/ssh/ssh_host_ed25519_key
/etc/ssh/ssh_host_ed25519_key.pub
/etc/ssh/ssh_host_ecdsa_key
/etc/ssh/ssh_host_ecdsa_key.pub
/etc/ssh/ssh_host_rsa_key
/etc/ssh/ssh_host_rsa_key.pub
```

The server computes the exchange hash H, which covers the protocol versions, the algorithm-negotiation messages, the server's public key, the key-exchange data and the shared secret. For classical DH ([RFC 4253, section 8](https://www.rfc-editor.org/rfc/rfc4253.html#section-8)) it is:

$$H = \mathrm{HASH}(V_C \mathbin{\|} V_S \mathbin{\|} I_C \mathbin{\|} I_S \mathbin{\|} K_S \mathbin{\|} e \mathbin{\|} f \mathbin{\|} K)$$

Here V are the identification strings, I the KEXINIT messages, K_S the server's public key, e and f the public DH values; the fields are encoded as the protocol specifies. For other key-exchange methods the set of fields may differ slightly.

The server creates a digital signature:

$$S = \mathrm{Sign}(SK_{\mathrm{server}}, H)$$

The client receives the server's public key and the signature and verifies it:

$$\mathrm{Verify}(PK_{\mathrm{server}}, H, S)$$

If the check succeeds, the client knows that the other side holds the matching private key. But does this public key really belong to the right server? That needs an independent trust mechanism.

#### What happens on the first connection?

```text
The authenticity of host 'server.example.com' can't be established.
ED25519 key fingerprint is SHA256:abc123...
Are you sure you want to continue connecting (yes/no/[fingerprint])? yes
```

This is TOFU — Trust On First Use. Once you confirm, the server's public key is stored on the client in `~/.ssh/known_hosts`. On later connections it is checked automatically.

The weakness of TOFU is that the very first connection may be intercepted. So it is good practice to check the server's fingerprint over an independent trusted channel. On the server itself it can be shown with:

```bash
ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
```

If the server's key changes unexpectedly, SSH warns about a possible attack. It is not necessarily an attack (the server may have been reinstalled), but the new fingerprint should be checked before the old entry is replaced. Do not switch off host-key checking just to get rid of the warning.

In corporate infrastructure the alternative to TOFU is SSH certificates signed by a trusted certificate authority (CA). The client then checks the certificate, its validity period and the server names it allows.

### Stage 5. Deriving session keys and encrypting

Once they have the shared secret K and the exchange hash H, both sides independently compute the cryptographic parameters they need. The hash H of the first exchange becomes the session identifier (session ID), which is kept through all later key re-exchanges (rekeying).

Classical SSH defines separate values for the two directions:

<!-- FIG:kdf -->
```text
                K + H + Session ID
                        |
                       KDF
                /               \
       Client -> server      Server -> client
       Encryption key       Encryption key
       MAC key              MAC key
       IV                   IV
```
<!-- /FIG -->

For example, under RFC 4253 the initial IV for the client → server direction is obtained by hashing the encoded K, H, the ASCII character `A` and the session ID; the letters B–F stand for the other parameters (the server → client IV, the encryption keys and the MAC keys). If more key material is needed, it is extended with further hashes.

Which parameters are actually used depends on the cipher. Modern authenticated-encryption (AEAD) algorithms provide confidentiality and integrity at once, without a separate HMAC key.

| Algorithm | Encryption | Integrity |
|---|---|---|
| AES-256-CTR + HMAC-SHA2 (EtM) | AES | HMAC |
| AES-256-GCM | AES | GCM |
| ChaCha20-Poly1305 | ChaCha20 | Poly1305 |

The sides send `SSH_MSG_NEWKEYS`, after which all further messages are protected by the negotiated keys. Each direction switches to the new keys at the moment NEWKEYS is sent or received. On a long-lived connection SSH periodically repeats the key exchange (rekeying).

#### The Terrapin attack and "strict" key exchange

Every SSH packet has an implicit sequence number that goes into the MAC. In 2023 F. Bäumer, M. Brinkmann and J. Schwenk presented the **Terrapin** attack (CVE-2023-48795): an active attacker inserts an extra message during the still unprotected key exchange, shifting the counters, and then silently deletes the first protected message (for example `EXT_INFO`, which announces the supported extensions). The `chacha20-poly1305@openssh.com` mode and CBC with EtM MACs were vulnerable. The attack reveals no data, but it weakens the integrity of the start of the session.

The fix is "strict KEX" (`kex-strict-c-v00@openssh.com` / `kex-strict-s-v00@openssh.com`, OpenSSH 9.6, December 2023): no stray messages are allowed during the first key exchange, and the packet counters are reset at every NEWKEYS. The protection works only if **both** sides support it. The case shows well that even strong algorithms must be glued into the protocol correctly.

Stages 1–5 belong to setting up the transport — the SSH Transport Layer Protocol ([RFC 4253](https://www.rfc-editor.org/rfc/rfc4253.html)).

### Stage 6. Authenticating the user

The client now has a protected channel and is confident of the server's identity (provided the host key was checked properly). But the server does not yet know whether the user is allowed in.

Authentication can use a password, a public key, a certificate or a combination of methods. Let us look at public-key authentication.

First the user creates a key pair, for example:

```bash
ssh-keygen -t ed25519
```

The client then holds:

```text
~/.ssh/id_ed25519      # Private key
~/.ssh/id_ed25519.pub  # Public key
```

The public key is added to the file of the corresponding account on the server: `~/.ssh/authorized_keys`. For example, if some way of logging in for the first time is available:

```bash
ssh-copy-id user@server.example.com
```

When connecting, the client creates a digital signature over data tied to the current session and the authentication request.

<!-- FIG:userauth -->
```text
Client                                   Server
Private key                              authorized_keys
    |                                         |
    | Sign(private key, session ID + request) |
    | ------ Username + public key ---------> |
    | ------ Signature ---------------------> |
    |                           Key allowed?  |
    |                       Signature valid?  |
    | <----- USERAUTH_SUCCESS --------------- |
```
<!-- /FIG -->

The user's private key never crosses the network. The signature is mathematically bound to the session identifier, the user name and the other fields of the request. So an intercepted signature cannot be replayed to log in to another SSH session. The client may first ask whether a public key is acceptable; a positive answer (`SSH_MSG_USERAUTH_PK_OK`) does not yet mean successful authentication.

This mechanism is defined in [RFC 4252, section 7](https://www.rfc-editor.org/rfc/rfc4252.html#section-7).

#### A significant error in the Teleport article

The caption of Figure 2 in the Teleport article reads: *"Only Alice's private key can decrypt a message signed with Alice's public key."* It swaps the roles of the private and public keys and mixes up signing with encryption.

The correct sequence for a digital signature is:

$$S = \mathrm{Sign}(SK, M)$$

$$\mathrm{Verify}(PK, M, S)$$

**The private key creates the signature. The public key verifies it.** This is not encryption and decryption. Ed25519 and ECDSA are digital-signature algorithms, not encryption algorithms at all. In the main text of the article, unlike the caption, the signature mechanism is described correctly.

### Stage 7. Opening a working channel

After successful authentication the SSH Connection Protocol starts ([RFC 4254](https://www.rfc-editor.org/rfc/rfc4254.html)). A single encrypted SSH connection can carry several logical channels at once.

<!-- FIG:channels -->
```text
       +------------ Encrypted SSH tunnel -----------+
Client | Shell / SFTP / TCP forwarding / Remote exec | Server
       +---------------------------------------------+
```
<!-- /FIG -->

SSH is not just a secure command line but a general-purpose transport for moving data, running commands and tunnelling network connections. TCP port forwarding protects the stretch between the SSH client and the SSH server; the rest of the path is not necessarily encrypted.

## 4. RSA, DSA, ECDSA and Ed25519 compared

These are digital-signature algorithms for authentication, not algorithms for encrypting SSH traffic.

| Algorithm | Mathematical basis | Nominal key size, bits | Approximate classical security, bits |
|---|---|---:|---:|
| RSA | Integer factorization | 2048 | 112 |
| RSA | Integer factorization | 3072 | 128 |
| RSA | Integer factorization | 4096 | ~150 |
| DSA (SSH) | Discrete logarithm | 1024 | 80 |
| ECDSA P-256 | Elliptic curves | 256 | 128 |
| ECDSA P-384 | Elliptic curves | 384 | 192 |
| Ed25519 | Edwards curve | 256 | ~128 |

<!-- FIG:strength -->
RSA-3072, ECDSA P-256 and Ed25519 have roughly comparable classical security despite their different nominal key sizes.
<!-- /FIG -->

A smaller key does not mean weaker cryptography: the underlying mathematical problems differ in difficulty. The estimates are approximate ([NIST SP 800-57](https://csrc.nist.gov/pubs/sp/800/57/pt1/r5/final)); the sizes of key files and signatures differ from the nominal parameter sizes. Note that the whole "security" column refers to **classical** computers. None of these rows protects against a quantum computer (see section 6).

### Which statements in the Teleport article need correcting

- **RSA:** remains sound with a long enough key and SHA-2. Disabling the `ssh-rsa` signature algorithm (with SHA-1) does not mean disabling RSA as such: `rsa-sha2-256` and `rsa-sha2-512` exist ([RFC 8332](https://www.rfc-editor.org/rfc/rfc8332.html)).
- **Default key:** the article says `ssh-keygen` creates RSA keys by default. That is out of date: since OpenSSH 9.5 (October 2023) the default has been Ed25519, and in the development branch since December 2026 it is ECDSA P-384 (see below).
- **The security criterion** is stated backwards in the article: "can the public key be derived from the private key?". The public key can always be derived from the private key — that is how keys are made. The security question is whether the **private** key can be derived from the public one.
- **DSA:** is indeed obsolete. Support was removed from OpenSSH entirely in 10.0 (April 2025).
- **ECDSA:** the author is overly critical ("the only gain is speed and length, not security"). Implemented correctly, ECDSA remains secure. The problem of random numbers during signing is solved by deterministic nonce generation ([RFC 6979](https://www.rfc-editor.org/rfc/rfc6979.html)) or a reliable random generator.
- **Ed25519:** a compact, fast and robust algorithm. Deterministic nonces reduce the chance of several implementation mistakes, but do not make the algorithm invulnerable.

### Update: December 2026

Between 3 and 6 December 2026 several related changes landed in the OpenSSH development branch:

- **3 December** — `ssh-keygen` without `-t` creates an ECDSA P-384 key instead of Ed25519 (commit `5b63da2`; see this [overview](https://dev.ponkotsu.dev/entry/openssh-ssh-keygen-default-ecdsa-p384-ed25519-en)). The choice of 384 bits is justified by the 192-bit security level in NIST SP 800-57.
- **4 December** — the signature-algorithm preference order changed: the hybrid `ssh-mldsa44-ed25519` comes first, then `ecdsa-sha2-nistp384`, and only then `ssh-ed25519`.
- **5–6 December** — a composite ML-DSA-87 + ECDSA P-384 signature was added (`ssh-mldsa87-p384`, not yet enabled by default), together with support for ES384 FIDO keys.

These are changes in the development branch, not in a released version: 10.6p2 does not have them. Existing Ed25519 keys keep working, and they can still be created explicitly (`ssh-keygen -t ed25519`). The changes followed straight after the NSA advisory of 2 December and the accompanying statements (section 6.9). There are no publicly known practical attacks on Ed25519; all the classical algorithms listed, P-384 included, remain vulnerable to a future quantum computer.

## 5. What happens if a key is compromised?

The Teleport article does not cover an important SSH property in enough detail: **forward secrecy**.

Suppose an attacker recorded all the encrypted network traffic and a year later got hold of one of the private keys.

| Compromised key | Consequences |
|---|---|
| User's private key | Can log in as the user for as long as the key is authorized |
| Server's private key | Can impersonate the server in an active attack |
| Temporary DH private key | Can recover the secret of that particular exchange |
| Session encryption key | Can decrypt the corresponding direction of traffic while that key was in use |

With a proper ephemeral key exchange and deletion of the temporary secrets, compromising a long-term server or user key does **not by itself allow previously recorded SSH sessions to be decrypted**. This is one of the main reasons authentication keys and session keys are kept separate. The protection does not cover an attacker who gets at the unencrypted data on an endpoint.

**An important caveat: forward secrecy does not protect against a quantum computer.** The attacker does not even need the deleted temporary keys: the public values A and B were recorded together with the traffic, and a quantum computer will make it possible to compute the secret a (or b) from them, and hence K. So a session set up today with classical X25519 could be decrypted years from now — as soon as a sufficiently powerful quantum computer appears. This is exactly the gap that post-quantum key exchange closes.

## 6. SSH and post-quantum cryptography

### 6.1. Why a quantum computer is dangerous

A quantum computer is not "a very fast ordinary computer". It speeds up only certain classes of problems, but two of them bear directly on cryptography:

- **Shor's algorithm** (1994) factors integers and solves the discrete logarithm problem in polynomial time — both in multiplicative groups and on elliptic curves. This breaks RSA, DSA, DH, ECDH (X25519), ECDSA and Ed25519 — **regardless of key length**: a longer key only raises the requirements on the quantum computer, it does not change the picture in principle.
- **Grover's algorithm** (1996) speeds up brute-force search quadratically: searching among 2^n^ possibilities takes about 2^n/2^ steps. For symmetric ciphers and hash functions this means "half" the bit security in theory; in practice Grover parallelizes poorly, so AES-128 is still considered acceptable, and AES-256 and ChaCha20 (256 bits) have a wide margin.

| Algorithm | Against Shor's algorithm | Against Grover's algorithm |
|---|---|---|
| RSA, DSA, DH | Broken | — |
| ECDSA, Ed25519, X25519, P-384 | Broken | — |
| AES-256, ChaCha20 | Not applicable | Ample margin |
| SHA-256, SHA-512 | Not applicable | Ample margin |
| ML-KEM, ML-DSA, SLH-DSA | Resistant (as far as is known) | Resistant |

So the symmetric part of SSH (traffic encryption, MACs, hashes) will survive the arrival of a quantum computer. Both asymmetric parts are at risk: **key exchange** and **signatures**.

### 6.2. How close is it?

A cryptographically relevant quantum computer (CRQC) does not exist yet. But estimates of the resources it needs have fallen fast in recent years:

| Year | Work | Problem | Estimate |
|---|---|---|---|
| 2019 | Gidney, Ekerå | RSA-2048 | ~20 million physical qubits, ~8 hours |
| 2025 | Gidney | RSA-2048 | < 1 million noisy qubits, < 1 week |
| 2026 | Babbush, Gidney et al. (Google) | 256-bit elliptic curve | < 1200 logical qubits, < 0.5 million physical, minutes |

The last result matters for SSH: it concerns 256-bit elliptic curves — the same class as X25519 and Ed25519. By this estimate elliptic curves are an easier target than RSA-2048, and the attack itself takes minutes on a suitable machine. The authors did not publish the quantum circuits themselves; instead they confirmed their parameters with a zero-knowledge proof.

The OpenSSH project's page on [post-quantum cryptography](https://www.openssh.com/pq.html) gives a common estimate: a CRQC will appear in 5–20 years, with many expecting one in the mid-2030s.

**Mosca's inequality** (M. Mosca, 2015–2018) is a handy way to judge the urgency. Let:

- *x* — how many years the data must stay secret;
- *y* — how many years the migration to new cryptography will take;
- *z* — how many years until a CRQC exists.

If x + y > z, the problem already exists: data sent today will be exposed before its secrecy period runs out.

<!-- FIG:mosca -->
```text
today -----------------------------------------------> time
|<-- y: migration to PQC -->|<-- x: secrecy lifetime -->|
|<----------- z: until a CRQC ----------->|
                                          ^ data already exposed
```
<!-- /FIG -->

### 6.3. "Store now, decrypt later": why key exchange comes first

For key exchange the threat exists today. An attacker can record encrypted traffic now and decrypt it later, once they have a quantum computer (store now, decrypt later, also called harvest now, decrypt later). As shown in section 5, forward secrecy does not help here.

Signatures are a different matter. A signature is checked at connection time; to impersonate a server, the attacker needs a quantum computer **during** the attack. Forging a signature after the fact for a session that has already ended is pointless. Therefore:

- **post-quantum key exchange** is needed now — and OpenSSH has had it on by default since 2022;
- **post-quantum signatures** must be in place before a CRQC appears. That is not an unlimited deadline either: long-term server keys, certificate-authority (CA) keys and hardware keys take years to replace, and `known_hosts` and `authorized_keys` entries are scattered over many machines.

### 6.4. KEMs: how ML-KEM works

Classical DH is symmetric: both sides perform the same steps. Post-quantum key exchange is usually built differently — as a **key encapsulation mechanism** (KEM) with three operations:

- **KeyGen()** → (pk, sk): the client creates a temporary key pair and sends pk;
- **Encaps(pk)** → (ct, K): using pk, the server obtains a random secret K and a ciphertext ct, which it sends to the client;
- **Decaps(sk, ct)** → K: the client recovers the same secret K.

<!-- FIG:kem -->
```text
Client                                    Server
KeyGen() -> (pk, sk)
    | ------------- pk ---------------------> |
    |                     Encaps(pk) -> (ct, K)
    | <------------ ct ---------------------- |
Decaps(sk, ct) -> K                           K
```
<!-- /FIG -->

ML-KEM (formerly CRYSTALS-Kyber, standard [FIPS 203](https://csrc.nist.gov/pubs/fips/203/final), August 2024) is based on the **Module Learning With Errors** problem: find a secret vector from a system of linear equations, each with a small random "noise" added. Without the noise this is ordinary linear algebra; with the noise the problem is, as far as is known, hard even for quantum computers.

The price is size. For comparison:

| Algorithm | Client public key, bytes | Server reply, bytes | Shared secret, bytes |
|---|---:|---:|---:|
| X25519 | 32 | 32 | 32 |
| ML-KEM-768 | 1184 | 1088 | 32 |
| sntrup761 (NTRU Prime) | 1158 | 1039 | 32 |
| `mlkem768x25519-sha256` | 1216 | 1120 | 32 |

For SSH the extra 2 KB at connection setup is practically unnoticeable, and in speed ML-KEM is comparable to X25519 and noticeably faster than the earlier sntrup761 hybrid.

### 6.5. Hybrid key exchange in SSH

<!-- FIG:hybrid -->
```text
     X25519                    ML-KEM-768
        |                          |
       K1                         K2
        +-----------+--------------+
                    |
          K = SHA256(K2 || K1)
                    |
                  SSH KDF
                    |
              Session keys
```
<!-- /FIG -->

Two mechanisms produce two shared secrets. X25519 is key agreement on an elliptic curve; ML-KEM is key encapsulation, as described above. In a single message the client sends its ML-KEM public key and its X25519 public value; the server replies with the ML-KEM ciphertext and its own X25519 value. For `mlkem768x25519-sha256` the combined secret is SHA-256 of the concatenation of the ML-KEM secret and the X25519 secret (both fixed-length byte strings, not `mpint` numbers as in classical SSH). From there K is used by the usual SSH machinery: the exchange hash H, the server signature, the KDF.

The idea of a hybrid: confidentiality holds as long as **at least one** of the two mechanisms stays secure. If a weakness is ever found in ML-KEM, the protection is no worse than classical X25519; if a quantum computer appears, ML-KEM provides the protection.

The hybrid exchange is specified in [RFC 10042](https://www.rfc-editor.org/rfc/rfc10042.html) (August 2026). Besides `mlkem768x25519-sha256`, it defines `mlkem768nistp256-sha256` and `mlkem1024nistp384-sha384` (the latter matches the NSA CNSA 2.0 requirements: ML-KEM-1024 + P-384). OpenSSH so far implements only the X25519 variant, plus the earlier `sntrup761x25519-sha512` hybrid based on NTRU Prime (the default since version 9.0).

Post-quantum key exchange and post-quantum authentication are different things: using ML-KEM for key exchange does not make a classical Ed25519 signature post-quantum.

### 6.6. Families of post-quantum algorithms and the NIST standards

Post-quantum algorithms rest on problems for which no efficient quantum algorithms are known. The main families:

| Family | Hard problem | Examples | Status |
|---|---|---|---|
| Lattices | Shortest vector, LWE, NTRU | ML-KEM (FIPS 203), ML-DSA (FIPS 204), FN-DSA/Falcon, NTRU Prime | Standardized; the basis of most deployments |
| Hash functions | Security of the hash function | SLH-DSA/SPHINCS+ (FIPS 205), XMSS, LMS | The most conservative assumptions; large signatures |
| Error-correcting codes | Decoding a random linear code | HQC (chosen by NIST in 2025), Classic McEliece | Backup KEM on different mathematics |
| Isogenies | Finding an isogeny between curves | SIKE | **Broken** in 2022 |
| Multivariate polynomials | Solving systems of quadratic equations | Rainbow | **Broken** in 2022 |

The last two rows are an important lesson. **SIKE** survived several rounds of the NIST competition, but in 2022 W. Castryck and T. Decru found an attack that recovers the key in about an hour on a single core of an ordinary computer. In the same year W. Beullens showed that **Rainbow** can be broken "in a weekend on a laptop". In July 2026 Anthropic researchers, working with the Claude model, [found](https://www.anthropic.com/research/discovering-cryptographic-weaknesses) a new attack on the candidate **HAWK** that halves its effective security.

The new algorithms have not yet had the decades-long trial by time that RSA and elliptic curves have had. That is why they are deployed today **as hybrids** with classical ones: a single unexpected discovery will not bring down the whole defence.

### 6.7. Post-quantum signatures in SSH

For signatures OpenSSH uses the same hybrid approach — **composite signatures**: the key has two parts, the signature consists of two signatures, and verification succeeds only if **both** are valid.

| SSH algorithm | Components | Status in OpenSSH |
|---|---|---|
| `ssh-mldsa44-ed25519` | ML-DSA-44 + Ed25519 | experimental since 10.4, enabled since 10.6 |
| `ssh-mldsa87-p384` | ML-DSA-87 + ECDSA P-384 | development branch (December 2026), not enabled by default |

ML-DSA (formerly CRYSTALS-Dilithium, [FIPS 204](https://csrc.nist.gov/pubs/fips/204/final)) is also lattice-based. The cost of post-quantum signatures is even more visible than for KEMs:

| Signature | Public key, bytes | Signature, bytes |
|---|---:|---:|
| Ed25519 | 32 | 64 |
| ECDSA P-384 | 97 | ~104 |
| RSA-3072 | ~384 | 384 |
| FN-DSA-512 (Falcon) | 897 | ~666 |
| ML-DSA-44 | 1312 | 2420 |
| ML-DSA-44 + Ed25519 | 1344 | 2484 |
| ML-DSA-87 | 2592 | 4627 |
| SLH-DSA-SHA2-128s | 32 | 7856 |

<!-- FIG:sizes -->
Signature size, bytes: Ed25519 — 64; ECDSA P-384 — ~104; RSA-3072 — 384; ML-DSA-44 — 2420; ML-DSA-87 — 4627; SLH-DSA-128s — 7856.
<!-- /FIG -->

Why does SSH not use stateful hash-based signatures (**XMSS**, LMS)? Each of their one-time signatures must be used exactly once, so the key has to keep a counter. Copying the key to another machine, restoring it from a backup or rolling back a virtual machine can lead to the state being reused and the key being completely compromised. OpenSSH's experimental XMSS support was never enabled by default and was removed in version 10.1. SLH-DSA needs no state, but its signatures are very large.

A hybrid key can be created like this (OpenSSH 10.6 and later):

```bash
ssh-keygen -t mldsa44-ed25519
```

Only servers that know this algorithm will accept the key. So in practice it makes sense to keep two keys — the new hybrid one and a classical one for older servers.

### 6.8. Post-quantum support in OpenSSH: a timeline

From the [official release notes](https://www.openssh.org/releasenotes.html):

| OpenSSH version | Change |
|---|---|
| 9.0, April 2022 | Hybrid `sntrup761x25519-sha512` (NTRU Prime + X25519) by default |
| 9.9, September 2024 | `mlkem768x25519-sha256` added |
| 10.0, April 2025 | `mlkem768x25519-sha256` becomes the default; DSA removed |
| 10.1, October 2025 | Client warns about non-post-quantum KEX (`WarnWeakCrypto`); XMSS removed |
| 10.4, July 2026 | Experimental composite ML-DSA-44 + Ed25519 signature |
| 10.6, October 2026 | `ssh-mldsa44-ed25519` enabled; the server also logs non-post-quantum KEX |
| 10.6p2, November 2026 | `ssh-mldsa44-ed25519` also allowed as a CA signature |
| development branch, December 2026 | Default key ECDSA P-384; ML-DSA-44 + Ed25519 hybrid first in the signature list; `ssh-mldsa87-p384` |

The warning introduced in 10.1 looks like this:

```text
** WARNING: connection is not using a post-quantum key exchange algorithm.
** This session may be vulnerable to "store now, decrypt later" attacks.
** The server may need to be upgraded. See https://openssh.com/pq.html
```

### 6.9. December 2026: the transition speeds up

In early December 2026 the post-quantum transition suddenly became a practical matter:

- **On 2 December** the NSA published the advisory ["Immediate Actions to Push Toward Post-Quantum"](https://www.nsa.gov/Press-Room/Press-Releases-Statements/Press-Release-View/Article/4662430/nsa-advises-immediate-transition-to-post-quantum-cryptography-to-protect-nation/) for owners of US national security systems: inventory the cryptography in use (SSH included), move to TLS 1.3 with post-quantum key exchange, update PKI and code signing, and isolate whatever cannot be upgraded. On the same day Amazon, Anthropic, Apple, Cloudflare, Google, Meta, Microsoft, OpenAI and Oracle issued a [joint statement](https://www.anthropic.com/news/joint-statement-post-quantum-cryptography) supporting a rapid move to the NIST standards.
- **On 5 December** Anthropic and OpenAI said in a [joint statement](https://www.anthropic.com/news/joint-statement-cryptography) that, while testing unreleased models, their researchers had independently found weaknesses in the mathematics underlying some of the cryptography used on the internet. The algorithms and methods were not disclosed; according to the companies, the findings do not affect NIST's post-quantum standards and pose no immediate threat, and the companies are moving their own migration to post-quantum cryptography up to the first half of 2027.

Which algorithms are affected is not publicly known, so it is too early to draw conclusions about specific curves (such as Ed25519). But the practical conclusion does not depend on it: both the quantum estimates and these events point the same way — post-quantum key exchange everywhere and a gradual move to hybrid signatures.

## 7. Seeing all these stages on your own computer

Almost everything described above can be seen in SSH's diagnostic output:

```bash
ssh -vvv user@server.example.com
```

Typical messages (the exact format depends on the version):

| Message | What is happening |
|---|---|
| `Connection established` | TCP connection established |
| `Remote protocol version 2.0` | Version negotiation |
| `SSH2_MSG_KEXINIT sent` | Algorithm lists exchanged |
| `kex: algorithm: mlkem768x25519-sha256` | Key-exchange algorithm chosen |
| `kex: host key algorithm: ssh-ed25519` | Server authentication algorithm chosen |
| `kex: server->client cipher: chacha20-poly1305@openssh.com MAC: <implicit>` | Cipher chosen (AEAD, no separate MAC) |
| `Server host key: ssh-ed25519 SHA256:...` | Server key received |
| `SSH2_MSG_NEWKEYS received` | New keys activated |
| `Offering public key` | User key offered |
| `Server accepts key` | Server is willing to accept this key |
| `Authenticated ... using "publickey"` | Authentication complete |
| `Entering interactive session` | Working session opened |

Check the version of the installed client:

```bash
ssh -V
```

List the supported algorithms (not necessarily enabled by default):

```bash
ssh -Q kex
ssh -Q key
ssh -Q sig
ssh -Q cipher
ssh -Q mac
```

Show the effective client configuration for a particular server:

```bash
ssh -G server.example.com
```

It is `ssh -vvv` that shows the algorithms actually negotiated on a particular connection.

### Checking post-quantum readiness

Does the client have post-quantum key-exchange algorithms?

```bash
ssh -Q kex | grep -E 'mlkem|sntrup'
```

For example, OpenSSH 9.6 from Ubuntu 24.04 prints only `sntrup761x25519-sha512@openssh.com` — it has no ML-KEM yet, but it already has a post-quantum hybrid. OpenSSH 10.x also prints `mlkem768x25519-sha256`.

Which key exchange is actually chosen when connecting to a server:

```bash
ssh -v server.example.com exit 2>&1 | grep 'kex: algorithm'
```

Which algorithms the server offers (on the server itself, as root):

```bash
sudo sshd -T | grep -i kexalgorithms
```

On a server running OpenSSH 9.9 or later you can leave only the post-quantum hybrids (an older sshd does not know the name `mlkem768x25519-sha256` and will refuse to start with this line; clients older than OpenSSH 9.0 will not be able to connect):

```text
# /etc/ssh/sshd_config
KexAlgorithms mlkem768x25519-sha256,sntrup761x25519-sha512,sntrup761x25519-sha512@openssh.com
```

After changing the configuration, check it with `sudo sshd -t`, and do not close your current session until you have confirmed that a new connection works.

## 8. Summary: what is stored where

| Key or file | Client | Server | Sent over the network |
|---|:---:|:---:|:---:|
| User's private key | Yes | No | No |
| User's public key | Yes | Yes | Yes, inside the protected channel |
| Server's private key | No | Yes | No |
| Server's public key | Yes | Yes | Yes |
| `known_hosts` | Yes | — | No |
| `authorized_keys` | — | Yes | No |
| Temporary DH / KEM private keys | Its own | Its own | No |
| Temporary DH public values, KEM key and ciphertext | Yes | Yes | Yes |
| Shared secret K | Yes | Yes | No |
| AES/ChaCha20 session keys | Yes | Yes | No |

The table describes a typical OpenSSH session with ordinary file-based authentication. Certificates, hardware keys, agents and centralized key sources can change the details of storage and exchange.

**The fundamental idea of SSH:** asymmetric cryptography handles agreeing on a secret and proving who the parties are, while symmetric cryptography encrypts the data efficiently. It is this division of labour that makes SSH secure, fast and flexible at the same time — and lets the asymmetric parts be replaced with post-quantum ones without touching the rest of the protocol.

## Sources and further reading

**SSH standards**

- [RFC 4251 — SSH Protocol Architecture](https://www.rfc-editor.org/rfc/rfc4251.html) — protocol architecture.
- [RFC 4252 — SSH Authentication Protocol](https://www.rfc-editor.org/rfc/rfc4252.html) — user authentication.
- [RFC 4253 — SSH Transport Layer Protocol](https://www.rfc-editor.org/rfc/rfc4253.html) — transport and key exchange.
- [RFC 4254 — SSH Connection Protocol](https://www.rfc-editor.org/rfc/rfc4254.html) — channels.
- [RFC 8332 — RSA Keys with SHA-2](https://www.rfc-editor.org/rfc/rfc8332.html) — modern RSA signatures in SSH.
- [RFC 8709 — Ed25519 and Ed448 Public Key Algorithms for SSH](https://www.rfc-editor.org/rfc/rfc8709.html).
- [RFC 8731 — Curve25519 and Curve448 for SSH](https://www.rfc-editor.org/rfc/rfc8731.html) — X25519.
- [RFC 9142 — Key Exchange Method Updates and Recommendations for SSH](https://www.rfc-editor.org/rfc/rfc9142.html).
- [RFC 10042 — PQ/T Hybrid Key Exchange with ML-KEM for Use in SSH](https://www.rfc-editor.org/rfc/rfc10042.html) — hybrid key exchange.
- [draft-miller-sshm-mldsa44-ed25519-composite-sigs](https://datatracker.ietf.org/doc/draft-miller-sshm-mldsa44-ed25519-composite-sigs/) — the ML-DSA-44 + Ed25519 composite signature.

**OpenSSH**

- [OpenSSH Release Notes](https://www.openssh.org/releasenotes.html) — changes by version.
- [OpenSSH: Post-Quantum Cryptography](https://www.openssh.com/pq.html) — the project's position and an explanation of the warning.

**Post-quantum cryptography**

- [FIPS 203 — ML-KEM](https://csrc.nist.gov/pubs/fips/203/final), [FIPS 204 — ML-DSA](https://csrc.nist.gov/pubs/fips/204/final), [FIPS 205 — SLH-DSA](https://csrc.nist.gov/pubs/fips/205/final) (NIST, 2024).
- [NIST SP 800-57 Part 1 Rev. 5](https://csrc.nist.gov/pubs/sp/800/57/pt1/r5/final) — estimates of classical cryptographic strength.
- P. W. Shor. Algorithms for quantum computation: discrete logarithms and factoring. FOCS 1994.
- L. K. Grover. A fast quantum mechanical algorithm for database search. STOC 1996.
- M. Mosca. Cybersecurity in an era with quantum computers: will we be ready? IEEE Security & Privacy, 16(5), 2018.
- C. Gidney, M. Ekerå. [How to factor 2048 bit RSA integers in 8 hours using 20 million noisy qubits](https://doi.org/10.22331/q-2021-04-15-433). Quantum 5, 433 (2021).
- C. Gidney. [How to factor 2048 bit RSA integers with less than a million noisy qubits](https://arxiv.org/abs/2505.15917). arXiv:2505.15917 (2025).
- R. Babbush, C. Gidney et al. [Securing Elliptic Curve Cryptocurrencies against Quantum Vulnerabilities: Resource Estimates and Mitigations](https://arxiv.org/abs/2603.28846). arXiv:2603.28846 (2026).
- W. Castryck, T. Decru. [An efficient key recovery attack on SIDH](https://eprint.iacr.org/2022/975). Eurocrypt 2023.
- W. Beullens. [Breaking Rainbow Takes a Weekend on a Laptop](https://eprint.iacr.org/2022/214). Crypto 2022.
- Anthropic. [Discovering cryptographic weaknesses with Claude](https://www.anthropic.com/research/discovering-cryptographic-weaknesses) (July 2026).

**Attacks on the protocol**

- F. Bäumer, M. Brinkmann, J. Schwenk. [Terrapin Attack: Breaking SSH Channel Integrity By Sequence Number Manipulation](https://terrapin-attack.com/). USENIX Security 2024.

**December 2026**

- NSA. [NSA Advises Immediate Transition to Post-Quantum Cryptography](https://www.nsa.gov/Press-Room/Press-Releases-Statements/Press-Release-View/Article/4662430/nsa-advises-immediate-transition-to-post-quantum-cryptography-to-protect-nation/) (2 December 2026) and the [advisory text (PDF)](https://media.defense.gov/2026/Dec/01/2004039413/-1/-1/0/CSA_Immediate_Actions_Push_Toward_PQC.PDF).
- [Joint statement on transition to post-quantum cryptography](https://www.anthropic.com/news/joint-statement-post-quantum-cryptography) (2 December 2026).
- [Joint statement from Anthropic and OpenAI on recent advances in cryptography](https://www.anthropic.com/news/joint-statement-cryptography) (5 December 2026).
- [OpenSSH switches ssh-keygen default to ECDSA P-384](https://dev.ponkotsu.dev/entry/openssh-ssh-keygen-default-ecdsa-p384-ed25519-en) (an overview of the changes of 3–6 December).

**The original article**

- [Teleport: Comparing SSH Keys: RSA, DSA, ECDSA, or EdDSA?](https://goteleport.com/blog/comparing-ssh-keys/) — the article this discussion started from.

*This article was written specially for [hatkapina.cc](https://hatkapina.cc/). The original text was written by ChatGPT; Claude checked it against primary sources, corrected and extended it (the post-quantum section, the Terrapin attack, new diagrams). The diagrams are simplified for teaching. Version and event information is current as of 6 December 2026.*
