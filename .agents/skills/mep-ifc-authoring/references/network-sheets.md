# Source network sheets, schedules and tags

## Export and reopen linked outlines

For an already verified complete source network, `source_network_drawing` exports
GUID-linked editable XY silhouettes per `docs/cad/SOURCE_NETWORK_DRAWING.md`. Keep
source scale/elevation/gauge assumptions and bounded numerical cleanup explicit.
DXF/preview success does not establish DWG reopening, plot or installation acceptance.
Preserve all original requirements and source models.

For closed GUID-linked source-network outlines, `ifc_native` supports scoped planar
zero-width LWPOLYLINE contours per `docs/air/NATIVE_NETWORK_CONTOURS.md`. Require actual
save/reopen/export, unchanged geometry/identity and fixed-scale PDF review. Keep
standalone visual-review receipts separate from producer pending states. This does not
accept installation detail, products or complete engineering.

## Build the schedule and place tags

For model-linked component/port/flow-path schedules, use `source_network_schedule` per
`docs/air/SOURCE_NETWORK_SCHEDULE.md` after verified source fitting analysis. Keep
GUID-keyed identities, inherited versus measured classification, typed lengths, absorbed
sections and null/signed losses. Schedule generation alone does not place N-tags. Use
the tagged-source pipeline for drawing placement. Do not carry tags across changed
identity sets without review.

For finite projected-network tag studies, use `source_network_tags` per
`docs/air/SOURCE_NETWORK_TAGS.md`. Require complete GUID/tag coverage, independent
graphic replay and saved-base preservation. Keep source ancestry/native/plot acceptance
separate. Preview/solver success is not engineering acceptance. Use
`source_network_tag_review` to replay saved tags against common verified
schedule/delivery ancestry and native export/PDF. Keep actual visual inspection in a
separate source-hashed receipt. Complete engineering remains pending.

## Deliver and inspect a tagged issue

For a single composed tagged-source delivery command, use `source_network_tag_pipeline`
per `docs/air/SOURCE_NETWORK_TAG_PIPELINE.md`. Require fresh host-selected output,
complete finite tag coverage and native/source review. Independently verify the package
and inspect its actual PDF. This starts from existing source-native delivery/schedule,
not an arbitrary brief.

AI clients can use `bsa_run_tagged_network_delivery` and
`bsa_inspect_tagged_network_delivery` per
`docs/workflow/MCP_TAGGED_NETWORK_DELIVERY.md`. Host fixes project root/AutoCAD. Client
paths are project-relative. Compare returned PDF/page identities and inspect the actual
image. Tool success does not establish complete engineering acceptance.
