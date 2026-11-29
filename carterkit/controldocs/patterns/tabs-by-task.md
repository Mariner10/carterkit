---
kind: pattern
id: tabs-by-task
family: watch a machine
title: Split tabs by job
intents: ["how many tabs", "organize into tabs", "live, schedule and history", "split a big layout", "what goes on which tab", "too many controls on one page", "greenhouse controller", "separate settings from live view"]
parts: [{"type": "tab", "role": "live readouts and quick controls"}, {"type": "tab", "role": "schedules and settings"}, {"type": "tab", "role": "history and charts"}]
surfaces: ["app"]
theme: botanical-greenhouse
rules: ["One tab per job: see now, set up, look back.", "Aim for three to five tabs; more means moving some of it to a second layout.", "Put the thing used most on the first tab; the tab bar is the navigation."]
exampleRef: intermediate/greenhouse
---

Tabs are for different tasks, not for fitting more controls. If two sets of controls are never used together, they belong on separate tabs. See the layout guide's `layout` page and the layout guide's `tabs-and-header` page.

Looks like: four tabs. Climate shows three gauges and a card with two toggles, a soil moisture line, a controller light and a mode switch. Schedule holds a misting card (two time pickers, burst slider, zone picker) and a vent threshold slider. Lights has a time picker and a colour picker. History has a chart over an event log. Green and earth colours, one accent.

Teaches: the layout guide's `tabs-and-header` page

## Parts

- **tab** (live readouts and quick controls)
- **tab** (schedules and settings)
- **tab** (history and charts)

## Rules

- One tab per job: see now, set up, look back.
- Aim for three to five tabs; more means moving some of it to a second layout.
- Put the thing used most on the first tab; the tab bar is the navigation.

## Example

Derived from `layout-library/intermediate/greenhouse`. Decodes as a full layout.

```json
{
  "name": "Greenhouse",
  "id": "tabs-by-task",
  "version": 1,
  "headerTitle": "GREENHOUSE · BAY 2",
  "accentColor": "#7BD88F",
  "theme": {
    "accentColor": "#7BD88F",
    "cornerRadius": 14,
    "fontDesign": "rounded",
    "tabBarTint": "#7BD88F",
    "pageBackgroundGradient": [
      "#07130C",
      "#0D2216",
      "#12301D"
    ],
    "surfacePrimary": "#A8F0C014",
    "surfaceSecondary": "#A8F0C00A",
    "borderColor": "#A8F0C02E",
    "foregroundColor": "#EFFFF4",
    "secondaryColor": "#9CC7AA",
    "toggle": {
      "trackActiveColor": "#7BD88F"
    },
    "slider": {
      "trackActiveColor": "#7BD88F"
    }
  },
  "appearance": {
    "colorScheme": "dark",
    "statusBarStyle": "light"
  },
  "tabs": [
    {
      "title": "Climate",
      "icon": "leaf.fill",
      "grid": {
        "columns": 4,
        "rows": 10
      },
      "children": [
        {
          "type": "gauge",
          "id": "gh-temp",
          "position": [
            0,
            0
          ],
          "span": [
            3,
            2
          ],
          "label": "Air Temp",
          "icon": "thermometer.medium",
          "min": 5,
          "max": 40,
          "step": 0.1,
          "formatValue": "suffix:°C",
          "arcAngle": 270,
          "arcRotation": 135,
          "colorBlend": 0.3,
          "segments": [
            {
              "limit": 12,
              "color": "#5AC8FA"
            },
            {
              "limit": 29,
              "color": "#7BD88F"
            },
            {
              "limit": 34,
              "color": "#FFB340"
            },
            {
              "limit": 40,
              "color": "#FF5A4F"
            }
          ],
          "defaultValue": 24.6,
          "sync": [
            {
              "method": "meshsocket",
              "type": "listen",
              "event": "broadcast",
              "filter": {
                "msg_type": "greenhouse_climate"
              },
              "valuePath": "temp_c"
            }
          ]
        },
        {
          "type": "gauge",
          "id": "gh-humidity",
          "position": [
            0,
            2
          ],
          "span": [
            3,
            2
          ],
          "label": "Humidity",
          "icon": "humidity.fill",
          "min": 0,
          "max": 100,
          "formatValue": "suffix:%",
          "arcAngle": 270,
          "arcRotation": 135,
          "colorBlend": 0.3,
          "segments": [
            {
              "limit": 45,
              "color": "#FFB340"
            },
            {
              "limit": 85,
              "color": "#5AC8FA"
            },
            {
              "limit": 100,
              "color": "#8E7CFF"
            }
          ],
          "defaultValue": 68,
          "sync": [
            {
              "method": "meshsocket",
              "type": "listen",
              "event": "broadcast",
              "filter": {
                "msg_type": "greenhouse_climate"
              },
              "valuePath": "humidity_pct"
            }
          ]
        },
        {
          "type": "gauge",
          "id": "gh-co2",
          "position": [
            3,
            0
          ],
          "span": [
            3,
            2
          ],
          "label": "CO₂",
          "icon": "aqi.medium",
          "min": 300,
          "max": 1600,
          "formatValue": "suffix: ppm",
          "gaugeStyle": "half",
          "segments": [
            {
              "limit": 600,
              "color": "#9CC7AA"
            },
            {
              "limit": 1200,
              "color": "#7BD88F"
            },
            {
              "limit": 1600,
              "color": "#FFB340"
            }
          ],
          "defaultValue": 842,
          "sync": [
            {
              "method": "meshsocket",
              "type": "listen",
              "event": "broadcast",
              "filter": {
                "msg_type": "greenhouse_climate"
              },
              "valuePath": "co2_ppm"
            }
          ]
        },
        {
          "type": "group",
          "id": "gh-actuators",
          "label": "Actuators",
          "position": [
            3,
            2
          ],
          "span": [
            4,
            2
          ],
          "grid": {
            "columns": 2,
            "rows": 4
          },
          "children": [
            {
              "type": "toggle",
              "id": "gh-vent",
              "position": [
                0,
                0
              ],
              "span": [
                2,
                2
              ],
              "label": "Roof Vent",
              "icon": "wind",
              "defaultValue": true,
              "action": {
                "method": "meshsocket",
                "mode": "broadcast",
                "event": "broadcast_request",
                "payload": {
                  "msg_type": "greenhouse_vent_set",
                  "open": "{{value}}"
                }
              },
              "sync": [
                {
                  "method": "meshsocket",
                  "type": "listen",
                  "event": "broadcast",
                  "filter": {
                    "msg_type": "greenhouse_actuators"
                  },
                  "valuePath": "vent_open"
                }
              ]
            },
            {
              "type": "toggle",
              "id": "gh-mister",
              "position": [
                2,
                0
              ],
              "span": [
                2,
                2
              ],
              "label": "Mister",
              "icon": "drop.fill",
              "defaultValue": false,
              "action": {
                "method": "meshsocket",
                "mode": "broadcast",
                "event": "broadcast_request",
                "payload": {
                  "msg_type": "greenhouse_mister_set",
                  "on": "{{value}}"
                }
              },
              "sync": [
                {
                  "method": "meshsocket",
                  "type": "listen",
                  "event": "broadcast",
                  "filter": {
                    "msg_type": "greenhouse_actuators"
                  },
                  "valuePath": "mister_on"
                }
              ]
            }
          ]
        },
        {
          "type": "sparkline",
          "id": "gh-soil",
          "position": [
            7,
            0
          ],
          "span": [
            2,
            4
          ],
          "label": "Soil Moisture · Bed A",
          "sparklineFill": true,
          "sparklinePoints": 60,
          "defaultValue": "[41,40,40,39,38,38,37,52,55,54,53,52,51,50,49]",
          "sync": [
            {
              "method": "meshsocket",
              "type": "listen",
              "event": "broadcast",
              "filter": {
                "msg_type": "greenhouse_soil"
              },
              "valuePath": "moisture_pct"
            }
          ]
        },
        {
          "type": "statusLight",
          "id": "gh-controller",
          "position": [
            9,
            0
          ],
          "span": [
            1,
            2
          ],
          "label": "Controller",
          "style": "badge",
          "pulse": true,
          "statusColors": {
            "online": "#7BD88F",
            "degraded": "#FFB340",
            "offline": "#FF5A4F"
          },
          "defaultValue": "online",
          "sync": [
            {
              "method": "meshsocket",
              "type": "listen",
              "event": "broadcast",
              "filter": {
                "msg_type": "greenhouse_status"
              },
              "valuePath": "controller"
            }
          ]
        },
        {
          "type": "segmentedControl",
          "id": "gh-mode",
          "position": [
            9,
            2
          ],
          "span": [
            1,
            2
          ],
          "options": [
            "auto",
            "manual"
          ],
          "optionLabels": [
            "Auto",
            "Manual"
          ],
          "style": "pills",
          "defaultValue": "auto",
          "action": {
            "method": "meshsocket",
            "mode": "broadcast",
            "event": "broadcast_request",
            "payload": {
              "msg_type": "greenhouse_mode_set",
              "mode": "{{value}}"
            }
          },
          "sync": [
            {
              "method": "meshsocket",
              "type": "listen",
              "event": "broadcast",
              "filter": {
                "msg_type": "greenhouse_status"
              },
              "valuePath": "mode"
            }
          ],
          "label": "Mode",
          "hideLabel": true
        }
      ]
    },
    {
      "title": "Schedule",
      "icon": "calendar.badge.clock",
      "grid": {
        "columns": 4,
        "rows": 8
      },
      "children": [
        {
          "type": "group",
          "id": "gh-mist-schedule",
          "label": "Misting Schedule",
          "position": [
            0,
            0
          ],
          "span": [
            6,
            4
          ],
          "grid": {
            "columns": 4,
            "rows": 6
          },
          "children": [
            {
              "type": "datePicker",
              "id": "gh-mist-start",
              "position": [
                0,
                0
              ],
              "span": [
                2,
                2
              ],
              "label": "First Cycle",
              "datePickerMode": "time",
              "datePickerStyle": "compact",
              "defaultValue": "2026-09-24T06:30:00Z",
              "action": {
                "method": "meshsocket",
                "mode": "broadcast",
                "event": "broadcast_request",
                "payload": {
                  "msg_type": "greenhouse_schedule_set",
                  "field": "mist_start",
                  "time": "{{value}}"
                }
              }
            },
            {
              "type": "datePicker",
              "id": "gh-mist-end",
              "position": [
                0,
                2
              ],
              "span": [
                2,
                2
              ],
              "label": "Last Cycle",
              "datePickerMode": "time",
              "datePickerStyle": "compact",
              "defaultValue": "2026-09-24T18:45:00Z",
              "action": {
                "method": "meshsocket",
                "mode": "broadcast",
                "event": "broadcast_request",
                "payload": {
                  "msg_type": "greenhouse_schedule_set",
                  "field": "mist_end",
                  "time": "{{value}}"
                }
              }
            },
            {
              "type": "slider",
              "id": "gh-mist-duration",
              "position": [
                2,
                0
              ],
              "span": [
                2,
                4
              ],
              "label": "Burst Length (s)",
              "min": 5,
              "max": 120,
              "step": 5,
              "defaultValue": 30,
              "minIcon": "drop",
              "maxIcon": "drop.fill",
              "continuous": false,
              "action": {
                "method": "meshsocket",
                "mode": "broadcast",
                "event": "broadcast_request",
                "payload": {
                  "msg_type": "greenhouse_schedule_set",
                  "field": "mist_seconds",
                  "seconds": "{{value}}"
                }
              }
            },
            {
              "type": "picker",
              "id": "gh-mist-zone",
              "position": [
                4,
                0
              ],
              "span": [
                2,
                4
              ],
              "label": "Zone",
              "pickerStyle": "menu",
              "options": [
                "all",
                "propagation",
                "tomatoes",
                "herbs",
                "orchids"
              ],
              "optionLabels": [
                "All Benches",
                "Propagation Bench",
                "Tomato Row",
                "Herb Shelf",
                "Orchid Corner"
              ],
              "defaultValue": "propagation",
              "action": {
                "method": "meshsocket",
                "mode": "broadcast",
                "event": "broadcast_request",
                "payload": {
                  "msg_type": "greenhouse_schedule_set",
                  "field": "mist_zone",
                  "zone": "{{value}}"
                }
              }
            }
          ]
        },
        {
          "type": "slider",
          "id": "gh-vent-threshold",
          "position": [
            6,
            0
          ],
          "span": [
            2,
            4
          ],
          "label": "Auto-Vent Above (°C)",
          "min": 18,
          "max": 35,
          "step": 0.5,
          "defaultValue": 27.5,
          "minIcon": "thermometer.low",
          "maxIcon": "thermometer.high",
          "continuous": false,
          "action": {
            "method": "meshsocket",
            "mode": "broadcast",
            "event": "broadcast_request",
            "payload": {
              "msg_type": "greenhouse_vent_threshold_set",
              "temp_c": "{{value}}"
            }
          }
        }
      ]
    },
    {
      "title": "Lights",
      "icon": "lightbulb.fill",
      "grid": {
        "columns": 4,
        "rows": 4
      },
      "children": [
        {
          "type": "datePicker",
          "id": "gh-lights-off",
          "position": [
            0,
            0
          ],
          "span": [
            2,
            4
          ],
          "label": "Grow Lights Off",
          "datePickerMode": "time",
          "datePickerStyle": "compact",
          "defaultValue": "2026-09-24T21:00:00Z",
          "action": {
            "method": "meshsocket",
            "mode": "broadcast",
            "event": "broadcast_request",
            "payload": {
              "msg_type": "greenhouse_lights_schedule_set",
              "off_time": "{{value}}"
            }
          }
        },
        {
          "type": "colorPicker",
          "id": "gh-light-color",
          "position": [
            2,
            0
          ],
          "span": [
            2,
            4
          ],
          "label": "Grow Light Spectrum",
          "defaultValue": "#C86BFA",
          "action": {
            "method": "meshsocket",
            "mode": "broadcast",
            "event": "broadcast_request",
            "payload": {
              "msg_type": "greenhouse_light_color_set",
              "hex": "{{value}}"
            }
          }
        }
      ]
    },
    {
      "title": "History",
      "icon": "chart.xyaxis.line",
      "grid": {
        "columns": 4,
        "rows": 8
      },
      "children": [
        {
          "type": "chart",
          "id": "gh-24h",
          "position": [
            0,
            0
          ],
          "span": [
            4,
            4
          ],
          "label": "Last 24 Hours",
          "formatValue": "decimal",
          "chartConfig": {
            "showLegend": true,
            "smooth": true,
            "scrub": true,
            "showGrid": false,
            "lineWidth": 2.5,
            "maxPoints": 96
          },
          "defaultValue": "{\"categories\": [\"00\", \"02\", \"04\", \"06\", \"08\", \"10\", \"12\", \"14\", \"16\", \"18\", \"20\", \"22\"], \"series\": [{\"name\": \"Temp °C\", \"type\": \"line\", \"color\": \"#7BD88F\", \"values\": [17.8, 17.1, 16.6, 16.9, 19.4, 23.2, 26.8, 28.1, 27.4, 24.6, 21.3, 19.2]}, {\"name\": \"Humidity %\", \"type\": \"area\", \"color\": \"#5AC8FA\", \"values\": [82, 85, 87, 86, 78, 66, 58, 55, 57, 63, 71, 77]}]}",
          "sync": [
            {
              "method": "meshsocket",
              "type": "listen",
              "event": "broadcast",
              "filter": {
                "msg_type": "greenhouse_history"
              },
              "valuePath": "series"
            }
          ]
        },
        {
          "type": "logConsole",
          "id": "gh-events",
          "position": [
            4,
            0
          ],
          "span": [
            4,
            4
          ],
          "label": "Event Log",
          "maxLines": 300,
          "showTimestamps": true,
          "fontSize": 11,
          "controlHeight": 220,
          "logColors": {
            "info": "#9CC7AA",
            "ok": "#7BD88F",
            "warn": "#FFB340",
            "error": "#FF5A4F"
          },
          "sync": [
            {
              "method": "meshsocket",
              "type": "listen",
              "event": "broadcast",
              "filter": {
                "msg_type": "greenhouse_log"
              },
              "valuePath": "line"
            }
          ],
          "defaultValue": [
            {
              "text": "Roof vent opened at 24.5 °C",
              "level": "ok"
            },
            {
              "text": "Mister ran 20 s in zone A",
              "level": "info"
            },
            {
              "text": "CO2 above 900 ppm",
              "level": "warn"
            },
            {
              "text": "Soil probe B offline",
              "level": "error"
            }
          ]
        }
      ]
    }
  ]
}
```
