---
kind: pattern
id: home-screen-widget-readout
family: watch a machine
title: Home Screen widget readout
intents: ["widget for room temperature", "home screen widget with live numbers", "glanceable readout widget", "medium widget with a trend", "smart home widget", "small widget with one number", "glance at the room without opening the app", "widget that shows temperature and humidity", "widget sizes small and medium"]
parts: [{"type": "gauge", "role": "main number, the first thing on the widget"}, {"type": "gauge", "role": "second number"}, {"type": "sparkline", "role": "24-point history under the numbers"}]
surfaces: ["app", "widget"]
theme: grouped
rules: ["Declare widgets[] with a scene per size family; give systemSmall its own one-gauge scene so it is never a cropped medium.", "Widgets cannot scroll or animate freely, so a scene is at most three rows.", "Use tier periodic for a readout that changes slowly; reserve realtime for live sessions.", "Control ids in a scene that do not exist are dropped, so keep them in step with the layout ids."]
exampleRef: intermediate/home-energy
---

A widget is a tiny readout the person never opens. Pick the one number, add a trend, and let each size family show a cut of the same scene. See the layout guide's `readouts` page.

## Parts

- **gauge** (main number, the first thing on the widget)
- **gauge** (second number)
- **sparkline** (24-point history under the numbers)

## Rules

- Declare widgets[] with a scene per size family; give systemSmall its own one-gauge scene so it is never a cropped medium.
- Widgets cannot scroll or animate freely, so a scene is at most three rows.
- Use tier periodic for a readout that changes slowly; reserve realtime for live sessions.
- Control ids in a scene that do not exist are dropped, so keep them in step with the layout ids.

## Example

Derived from `intermediate/home-energy`. Decodes as a full layout.

Looks like: a warm orange tab on four columns. A temperature gauge and a blue humidity gauge sit side by side at the top, a full-width temperature trend line runs under them, and a CO₂ line closes the tab. The small widget shows only the temperature gauge; the medium one shows both gauges over the trend.

Teaches: the layout guide's `beyond-the-app` page

```json
{
  "name": "Room Readout",
  "id": "home-screen-widget-readout",
  "version": 1,
  "headerTitle": "Room Readout",
  "accentColor": "#FF9F0A",
  "tabs": [
    {
      "title": "Room",
      "icon": "thermometer.medium",
      "grid": {
        "columns": 4,
        "rows": 5
      },
      "children": [
        {
          "type": "gauge",
          "id": "temp",
          "label": "Temperature",
          "min": 0,
          "max": 40,
          "defaultValue": 22,
          "formatValue": "suffix:°",
          "tint": "#FF9F0A",
          "sync": [
            {
              "method": "meshsocket",
              "type": "listen",
              "event": "broadcast",
              "valuePath": "temp",
              "filter": {
                "msg_type": "room_state"
              }
            }
          ],
          "position": [
            0,
            0
          ],
          "span": [
            2,
            2
          ]
        },
        {
          "type": "gauge",
          "id": "humidity",
          "label": "Humidity",
          "min": 0,
          "max": 100,
          "defaultValue": 45,
          "formatValue": "suffix:%",
          "tint": "#64D2FF",
          "sync": [
            {
              "method": "meshsocket",
              "type": "listen",
              "event": "broadcast",
              "valuePath": "humidity",
              "filter": {
                "msg_type": "room_state"
              }
            }
          ],
          "position": [
            0,
            2
          ],
          "span": [
            2,
            2
          ]
        },
        {
          "type": "sparkline",
          "id": "trend",
          "label": "Temperature trend",
          "min": 0,
          "max": 40,
          "defaultValue": 22,
          "sync": [
            {
              "method": "meshsocket",
              "type": "listen",
              "event": "broadcast",
              "valuePath": "temp",
              "filter": {
                "msg_type": "room_state"
              }
            }
          ],
          "position": [
            2,
            0
          ],
          "span": [
            1,
            4
          ]
        },
        {
          "type": "label",
          "id": "co2",
          "label": "CO₂",
          "defaultValue": 620,
          "formatValue": "suffix: ppm",
          "icon": "aqi.low",
          "position": [
            3,
            0
          ],
          "span": [
            1,
            4
          ],
          "sync": [
            {
              "method": "meshsocket",
              "type": "listen",
              "event": "broadcast",
              "valuePath": "co2",
              "filter": {
                "msg_type": "room_state"
              }
            }
          ]
        }
      ]
    }
  ],
  "glance": {
    "title": "Room",
    "icon": "thermometer.medium",
    "tint": "#FF9F0A",
    "hero": "temp",
    "slots": [
      "humidity",
      "co2"
    ],
    "live": {
      "tier": "periodic"
    },
    "widgets": [
      {
        "id": "small",
        "title": "Room now",
        "icon": "thermometer",
        "families": [
          "systemSmall",
          "accessoryCircular",
          "accessoryInline"
        ],
        "scene": {
          "columns": 1,
          "rows": [
            [
              {
                "tile": "gauge",
                "control": "temp"
              }
            ]
          ]
        }
      },
      {
        "id": "medium",
        "title": "Room readout",
        "icon": "thermometer.medium",
        "families": [
          "systemMedium",
          "systemLarge",
          "accessoryRectangular"
        ],
        "scene": {
          "columns": 2,
          "rows": [
            [
              {
                "tile": "gauge",
                "control": "temp"
              },
              {
                "tile": "gauge",
                "control": "humidity"
              }
            ],
            [
              {
                "tile": "sparkline",
                "control": "temp",
                "span": 2
              }
            ]
          ]
        },
        "systemSmall": {
          "columns": 1,
          "rows": [
            [
              {
                "tile": "gauge",
                "control": "temp"
              }
            ]
          ]
        }
      }
    ]
  }
}
```
