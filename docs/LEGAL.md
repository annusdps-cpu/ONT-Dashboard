# Legal notes

This document is general information, not legal advice. It is written for the
maintainer's context in Pakistan and may not apply where you live.

## Unofficial status

ONT Dashboard is an independent project. It is not affiliated with, endorsed by,
sponsored by, or supported by Huawei Technologies Co., Ltd. Huawei, EchoLife,
and HS8145C5 are trademarks of Huawei Technologies Co., Ltd. The project uses
those names only to describe the router model it is compatible with.

## Copyright

The project's own source is licensed under the MIT License. That license covers
the code and documentation in this repository, not Huawei firmware, Huawei web
assets, or third-party trademarks.

Do not add:

- Huawei firmware or extracted router web assets.
- Copied Huawei code or marketing material.
- Router dumps containing real credentials, MAC addresses, serial numbers, or
  personal data.
- Icons or images whose license does not permit redistribution.

The launcher artwork is a generic AI-generated router illustration. Its source
and conversion history are documented in [`assets.md`](assets.md). AI-generated
output may not be eligible for exclusive copyright in some jurisdictions; that
does not prevent the project from using it, but it is a reason to prefer a
simple original icon in a future release.

## Trademarks

Descriptive use of a product name to explain compatibility is generally lower
risk than using the name as the product's own brand. This project therefore:

- Uses the neutral name **ONT Dashboard**.
- Does not use Huawei logos or product renders as its identity.
- Includes a clear no-affiliation statement.
- Asks forks not to imply that they are official.

Trademark law varies by country. If Huawei or another rights holder objects,
the practical response is to rename or remove the disputed material and comply
with the hosting platform's notice process.

## Router terms and interoperability

The app talks to the router's own web interface using the owner's credentials.
It does not bypass authentication, modify firmware, or include exploits. Some
router or ISP terms may restrict automated access or reverse engineering, and
enforceability varies. Use the app only on a router you own or are authorized to
manage. Do not market it as a way to bypass access controls.

## Pakistan

Pakistan is a Berne Convention and TRIPS member. The Copyright Ordinance 1962
protects software as a literary work, and the Trade Marks Ordinance 2001 covers
registered marks and passing off. The Prevention of Electronic Crimes Act 2016
(PECA) prohibits unauthorized access.

This project does not copy Huawei code or firmware and does not bypass router
authentication. It requires the owner's credentials and talks to the same
interface the owner would use in a browser. That is generally lower risk than
distributing modified firmware or an access-bypass tool, but it is not a legal
guarantee.

Pakistani fair-dealing exceptions are narrower than US fair use, and there is no
broad interoperability exception equivalent to the EU's. The project therefore
keeps the compatibility use descriptive and does not include Huawei assets.

## Liability

The MIT License includes an “as is” warranty disclaimer and a limitation of
liability. The plain-language disclaimer is in [`../DISCLAIMER.md`](../DISCLAIMER.md).
Those terms reduce exposure but do not override mandatory consumer law,
statutory rights, or liability that cannot be excluded by law.

A free, non-commercial hobby project with clear warnings and safe defaults has a
lower practical risk than a paid or widely promoted product. If you monetize the
app, run a business around it, or receive a legal notice, consult a qualified
Pakistani IP/IT lawyer.

## Privacy

The app has no telemetry and no third-party requests. Router credentials are
memory-only unless the user enables the encrypted vault. See
[`../PRIVACY.md`](../PRIVACY.md).

## If you fork or redistribute

- Keep the MIT copyright and license notice.
- Keep the no-affiliation and no-warranty statements.
- Do not imply that your build is official or supported by this project.
- Do not use Huawei trademarks in a way that suggests Huawei endorsement.
- Do not add real router data or credentials to the repository.
