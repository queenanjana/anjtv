# Acceptance test fixtures

- `commercial_30s.mp4`: a 30-second SMPTE colour-bar clip with a 440 Hz tone, small enough to
  keep in the repository. Made with:

  ```sh
  ffmpeg -f lavfi -i "smptebars=size=160x120:rate=5" -f lavfi -i "sine=frequency=440:sample_rate=22050" \
    -t 30 -c:v libx264 -preset veryslow -crf 45 -c:a aac -b:a 16k -ac 1 -shortest commercial_30s.mp4
  ```
