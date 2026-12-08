---
paths:
  - "**/*.pl"
  - "**/*.pm"
  - "**/*.t"
  - "**/*.psgi"
---
# Perl

- Respect `.gitignore` / `.cursorignore` (see global rules): never read, search, or edit ignored paths such as `local/`, `blib/`, `_build/`, `.build/`, `MYMETA.*`, `Makefile` (generated), or `.env*`.

## Structure
- Every file starts with `use strict; use warnings;` (or `use v5.36;`, which enables both).
- **Typing:** new subs use `v5.36` signatures (`use v5.36; sub cancel ($order_id, %opts) { ... }`); validate argument types and shapes at module boundaries (public subs, request handlers), not deep inside.
- Put reusable logic in `.pm` modules under `lib/`; keep scripts thin.

## API Isolation
- Isolate HTTP/DB calls (`LWP`, `Mojo::UserAgent`, `DBI`) in dedicated service packages, not inline in scripts.
- Use DBI placeholders for all queries; never interpolate values into SQL.

## Dates & Times (UTC; format rules in global CLAUDE.md)
- Never use `localtime`; use `gmtime`. Core modules only, no extra install needed:
```perl
use POSIX qw(strftime);
use Time::HiRes qw(gettimeofday);

my ($s, $us) = gettimeofday();
my $ms       = sprintf '%03d', $us / 1000;
my $stamp    = strftime('%Y-%m-%dT%H:%M:%S', gmtime $s) . ".${ms}Z"; # 2026-12-05T18:49:12.345Z
my $compact  = strftime('%Y%m%d%H%M%S', gmtime $s) . $ms;          # 20261205184912345
```
- Parsing: require the trailing `Z`, split off `.SSS`, then `Time::Piece->strptime($s, '%Y-%m-%dT%H:%M:%S')` (core, treats input as UTC).
- DB (Oracle): `TO_CHAR(SYS_EXTRACT_UTC(SYSTIMESTAMP), 'YYYY-MM-DD"T"HH24:MI:SS.FF3"Z"')`.

## Reuse
- Prefer core modules (`List::Util`, `File::Spec`, `JSON::PP`, `Scalar::Util`) and installed CPAN modules over regex hacks or custom parsers.

## Quality & Testing
- Follow Perl::Tidy / Perl::Critic settings if the project has them (`.perltidyrc`, `.perlcriticrc`).
- Tests go in `t/` using Test2 or Test::More, whichever the project uses; run with `prove -lr t/`.
