# Cassandra 4.1 reads durations and sizes with their unit ("5000ms",
# "10240KiB"). The role defaults carry their own unit ("5s", "10MiB"), and the
# 4.1 template appends a fixed one, so each value must be converted to the
# unit the template appends. Regression for issue #200: "2m" was written as
# "2mms" and "5s" as "5ms".
#
# The override scenarios render the template to a file under /tmp in the
# container. Molecule destroys the container after the run, so no explicit
# teardown is needed. Scenarios run in order: the first one needs the node
# started by converge.
Feature: Cassandra 4.1 starts with the role's default durations and sizes

  Background:
    Given the cassandra role has installed Cassandra 4.1 with its default settings

  Scenario: The node starts with the default settings
    Then the cassandra service is active
    And the node accepts client connections
    And the log does not report a setting below its lowest accepted value

  Scenario: Default durations and sizes keep their meaning
    Then each duration in cassandra.yaml equals its default converted to the template's unit
    And each size in cassandra.yaml equals its default converted to the template's unit
    And an empty counter cache size is left for Cassandra to size

  Scenario Outline: An override keeps its meaning with or without a unit
    When the setting "<variable>" is set to "<value>"
    Then cassandra.yaml has "<setting>" set to "<rendered>"

    Examples:
      | variable                       | value  | setting              | rendered |
      | cassandra_read_request_timeout | 5000   | read_request_timeout | 5000ms   |
      | cassandra_read_request_timeout | 5s     | read_request_timeout | 5000ms   |
      | cassandra_read_request_timeout | 2m     | read_request_timeout | 120000ms |
      | cassandra_memtable_heap_space  | 2GiB   | memtable_heap_space  | 2048MiB  |
      | cassandra_counter_cache_size   | 100    | counter_cache_size   | 100MiB   |
      | cassandra_counter_cache_size   | 512KiB | counter_cache_size   | 0MiB     |

  Scenario: A value with an unknown unit is refused
    When the setting "cassandra_read_request_timeout" is set to "500us"
    Then the role refuses to write cassandra.yaml
