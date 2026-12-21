# The importer writes a GEXF citation network that chitragupta reads beside the bibliography

The owner wants to find papers the corpus is missing and to see which corpus
papers are influential. The importer builds a citation network of the corpus
papers, the outside papers they cite and the outside papers that cite them,
and writes it with networkx as GEXF to `papers/citation-network.gexf`.
chitragupta reads it, converts it for its cytoscape web app, and shows it.
This amends ADR-0001 (chitragupta read only the bibliography and `files/`) and
ADR-0007 (data chitragupta needs travels inside the bibliography): the network
is a third, optional input. Outside papers exist only in this file: never in
the bibliography, a lock or `files/`.

## The graph

A networkx `DiGraph`. A corpus paper's node ID is its citekey; an outside
paper's is its OpenAlex ID (`W` and digits), labelled `<surname> <year>`.
Every edge runs from the citing paper to the cited one and carries no
attributes. Every citekey in the bibliography is a node, matched or not.

Node attributes add what the bibliography cannot give; they do not repeat it.
A value that is unknown is left off the node (GEXF allows no empty value), and
a list is joined with `; ` (GEXF attribute values cannot be lists).

| Attribute | Nodes | Source | Serves |
| :--- | :--- | :--- | :--- |
| `kind` (`corpus`, `external`) | all | importer | colour: in the collection or not |
| `year` | all | bibliography, OpenAlex | timeline layout; repeated for corpus nodes because every node needs it |
| `cited_by_count` | matched | OpenAlex | global influence, node size |
| `fwci` | matched | OpenAlex | influence normalised for field and age |
| `citations_recent` (last three years) | matched | OpenAlex | still cited, or fading |
| `retracted` | matched | OpenAlex | reliability; a retracted source is a warning |
| `work_type` (article, review, preprint, …) | matched | OpenAlex | reviews as entry points; BibTeX types cannot say "review" |
| `subfield` | matched | OpenAlex topics | colour by field, in an outside vocabulary |
| `openalex` | matched corpus | OpenAlex | link out |
| `title`, `authors` (first three), `venue`, `doi`, `oa_url` | external | OpenAlex | the paper has no bibliography entry; `oa_url` is where to read it |
| `maybe_corpus` | external | importer | the title equals an unmatched corpus paper's; do not suggest it |
| `matched`, `unmatched_reason`, `missing_fields`, `candidates` | corpus | importer | why a citekey has no edges, and what would fix it |
| `same_work_as` | corpus | importer | which citekey holds the same OpenAlex work |

Not stored, because a reader derives them from the edges: how many corpus
papers cite or are cited by a node, whether an outside paper is cited or
citing, PageRank and other centralities.

The build record (format name and version, the SHA-256 of the bibliography it
was built from, the bounds) goes in `<meta><description>` as `key=value`
lines. networkx's writer has no place for graph attributes and drops them, so
the importer adds the element to the writer's tree before writing; networkx's
reader ignores it, and chitragupta reads it with the standard library's XML
parser. `<meta lastmodifieddate>` is the build date.

## GEXF, chitragupta's topic JSON, and the app's `data.js`

| | GEXF (this file) | `topic_graph.json` | `data.js` (cytoscape payload) |
| :--- | :--- | :--- | :--- |
| Readers | Gephi, networkx, igraph, graphology | chitragupta only | the web app only |
| Structure | flat: nodes, edges, typed scalar attributes | any nesting: per-edge evidence lists, hierarchy, communities, path tables | any JSON in each element's `data` |
| Typing | declared per attribute, with defaults | implied; checked by `payload.js` | implied |
| Time | spells and dynamic attributes | none | none (a year slider is app code) |
| Graph metadata | `<meta>`, ignored by networkx | top-level keys | top-level keys, if the converter copies them |
| Size | XML, about 3 to 5 times JSON; fine at a few hundred nodes | compact | compact |
| In the browser | needs converting | loads as `data.js` | loads directly |

GEXF suits this file because two packages exchange it and it is a plain
directed graph the owner can also open in Gephi. JSON suits the topic graph,
which never leaves chitragupta and needs nested evidence on its edges.
Converting GEXF to `data.js` loses only the self-description: declared types
and defaults, time data (none is stored) and `<meta>` unless copied. Edge IDs
need a prefix, since cytoscape IDs must be unique across nodes and edges.
`data.js` is a derived view; the GEXF stays the source.

## Considered Options

- **Custom JSON (`citation-network.json`).** Rejected: no tool outside
  chitragupta reads it, and the network is a plain graph that needs no
  nesting.
- **GraphML.** Also read by networkx and Gephi, but GEXF's time model leaves
  room for citations per year, and the owner chose GEXF.
- **Writing GEXF with the standard library's XML module.** It would avoid a
  dependency, but the owner chose networkx, which is pure Python and already
  in chitragupta's `full` install.
- **A `@comment{cg-network ...}` block in the bibliography**, as ADR-0007 did
  for collection names. Rejected: hundreds of nodes would bury the entries,
  and every bibliography change would need the web to rebuild it.
- **"Similar work" edges** (corpus papers sharing references, as in
  ResearchRabbit). Left out: neither goal needs them, chitragupta's
  embeddings already find similar content, and a second edge type would make
  every reader filter before counting citations. Adding them later is a MAJOR
  change.
- **chitragupta builds the graph from PDFs with GROBID** (chitragupta's
  `docs/GROBID-CITATION-GRAPH.md`). Rejected and abandoned in chitragupta: a
  PDF's reference list cannot show the papers that cite it, and GROBID needs a
  JDK and a long-running service.

## Consequences

- networkx becomes a dependency of the importer.
- A change to node IDs, edge meaning or an existing attribute is MAJOR; a new
  attribute is MINOR, since readers ignore attributes they do not know.
- The network can lag the bibliography; the hash in `<meta>` makes that
  visible rather than preventing it.
- chitragupta needs a GEXF reader and a converter to its cytoscape payload;
  networkx is only in its `full` install, so its base install reads the file
  with the standard library's XML parser.
