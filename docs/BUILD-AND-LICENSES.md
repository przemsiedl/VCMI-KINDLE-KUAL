# Runtime provenance

The engine comes from the official VCMI 1.7.5 source:
https://github.com/vcmi/vcmi/releases/tag/1.7.5

See VCMI-LICENSE.txt and the upstream source for license terms. The ARM hard-float build targets Debian 12 (Bookworm) userland and uses a private glibc loader so it does not replace the Kindle's system libraries. The corresponding upstream Debian source packages are available from https://sources.debian.org/ and https://snapshot.debian.org/. Shipped Debian package notices, where available from the build roots, are collected in debian-copyright/. The engine's own essential VCMI module is not original game data.

The engine build used CMake & Ninja with ARMv7 hard-float, Release (-O2 -g0 -DNDEBUG), and disabled the launcher, map editor, video, MMAI, Discord, bundled translations and Git-derived version metadata. The optional E Ink static creature previews are built from the corresponding source patch in patches/vcmi-1.7.5/static-creature-previews.patch; apply it to the upstream 1.7.5 source before building. The patch affects only dialog and recruitment previews when KINDLE_HEROES_EINK is static or slow; combat uses a separate renderer. The wrapper, the input bridge and the two generated graphics mods are external to the engine. The local network shim is included in source at tools/local-network.c.

Do not publish the installation profile, commercial game assets, or mods generated from those assets. Before redistributing the vendored runtime as a release, review the applicable redistribution requirements, including corresponding source for the exact distributed versions and any build changes.
