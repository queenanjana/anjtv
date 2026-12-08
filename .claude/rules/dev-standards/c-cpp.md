---
paths:
  - "**/*.c"
  - "**/*.h"
  - "**/*.cpp"
  - "**/*.cc"
  - "**/*.cxx"
  - "**/*.hpp"
  - "**/*.hh"
---
# C / C++

- Respect `.gitignore` / `.cursorignore` (see global rules): never read, search, or edit ignored paths such as `build/`, `cmake-build-*/`, `out/`, object files, binaries, or vendored/third-party folders the project ignores.

## Typing and Warnings
- Compile with `-Wall -Wextra -Werror` (or the project's documented flags); never silence a warning without a comment saying why.
- Fixed-width integer types (`int32_t`, `uint64_t`, `size_t` for sizes) at interfaces: public functions, structs shared across modules, file and wire formats.
- `const` by default: parameters, locals and member functions that don't modify state.
- Format with `clang-format` (the project's `.clang-format`, else its defaults); `scripts/test/lint.sh` checks it.

## Both
- Separate declarations (`.h`/`.hpp`) from implementations (`.c`/`.cpp`).
- Keep headers minimal; use forward declarations where possible and include what you use.
- Wrap hardware interfaces, sockets, and third-party C APIs behind clean wrapper modules/classes.
- Match the project's compiler flags and standard (check `CMakeLists.txt`); keep builds warning-free.

## Dates & Times (UTC; format rules in global CLAUDE.md)
- Never use `localtime()`; use `gmtime_r()` (C) or `std::chrono::system_clock` (C++, always UTC).
```cpp
// C++20
using namespace std::chrono;
auto now  = floor<milliseconds>(system_clock::now());
auto secs = floor<seconds>(now);
std::format("{:%FT%TZ}", now);                                   // 2026-12-05T18:49:12.345Z
std::format("{:%Y%m%d%H%M%S}{:03}", secs, (now - secs).count()); // 20261205184912345
```
```c
/* C11 */
struct timespec ts; timespec_get(&ts, TIME_UTC);
struct tm tm; gmtime_r(&ts.tv_sec, &tm);
char buf[32]; size_t n = strftime(buf, sizeof buf, "%Y-%m-%dT%H:%M:%S", &tm);
snprintf(buf + n, sizeof buf - n, ".%03ldZ", ts.tv_nsec / 1000000);  /* 2026-12-05T18:49:12.345Z */
```

## C++
- Default to the standard set in the build (assume C++17 if unspecified).
- Use RAII; no raw `new`/`delete`. Prefer `std::unique_ptr`, then `std::shared_ptr` only when ownership is truly shared.
- Use the STL (`std::vector`, `std::string_view`, `std::optional`, algorithms) and existing project libraries over custom data structures.
- Follow the project's policy on exceptions; don't introduce them into exception-free code.

## C
- Pair every allocation with a clear owner and release path; check every allocation and I/O return value.
- Prefer bounded functions (`snprintf`, `strncpy` with explicit termination) over unbounded ones.
- Reuse existing project utilities for strings, buffers, and containers before writing new ones.
