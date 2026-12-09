# medspaCy component comparison (M6)

386 configurations on 12 documents, both components in ents mode. medspaCy wrote 5,260 entities and speed_metal_oxide 5,442; 4,706 have the same offsets and label, with a maximum score difference of 0.0. 4,110 of 4,632 document runs give identical entities.

Each component's entities equal the first-entry projection of M3's groups for the same configuration and document in every case.

| M3 labels for the document | Document runs that differ | Example |
|---|---:|---|
| normalization | 150 | r000, unicode |
| normalization + ordering | 32 | r288, unicode |
| ordering | 340 | r000, tie |

Unexplained: 0.
