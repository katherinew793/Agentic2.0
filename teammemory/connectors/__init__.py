"""One connector per source. Each exposes `load(path) -> list[Document]`."""

from teammemory.connectors import confluence, discord, entire, jira

CONNECTORS = {
    "discord": discord,
    "confluence": confluence,
    "jira": jira,
    "entire": entire,
}
