// Ready-made looks: whole designs to put on with one click. Pictures: public/decor/look_<id>.webp.
import type { OfficeDesign } from "./officeDesign";

export const LOOKS: { id: string; name: string; design: OfficeDesign }[] = [
  {
    id: "cozy",
    name: "Cozy",
    design: {
      background: "sunrise",
      placed: {
        wall: "brick",
        floor: "wood",
        lounge: "curved",
        shelf: "original",
        drink: "coffee",
        vault: "oak",
        plant_corner: "fig",
        plant_door: "olive",
        plant_front: "original",
        plant_manager: "bonsai",
        painting_manager: "dunes",
        painting_lounge: "arches",
      },
    },
  },
  {
    id: "night",
    name: "Night",
    design: {
      background: "aurora",
      placed: {
        wall: "navy",
        floor: "marble",
        lounge: "corner",
        shelf: "aquarium",
        drink: "coffee",
        vault: "safe",
        plant_corner: "moon",
        plant_door: "snake",
        plant_front: "moon",
        plant_manager: "snake",
        painting_manager: "blue_hour",
        painting_lounge: "waves",
      },
    },
  },
  {
    id: "minimal",
    name: "Minimal",
    design: {
      background: "sky",
      placed: {
        wall: "original",
        floor: "original",
        lounge: "pebble",
        shelf: "original",
        drink: "original",
        vault: "original",
        plant_corner: "stones",
        plant_door: "sculpture",
        plant_front: "stones",
        plant_manager: "sculpture",
        painting_manager: null,
        painting_lounge: null,
      },
    },
  },
  {
    id: "jungle",
    name: "Jungle",
    design: {
      background: "meadow",
      placed: {
        wall: "original",
        floor: "wood",
        lounge: "original",
        shelf: "aquarium",
        drink: "original",
        vault: "oak",
        plant_corner: "monstera",
        plant_door: "fig",
        plant_front: "monstera",
        plant_manager: "original",
        painting_manager: "botanical",
        painting_lounge: "botanical",
      },
    },
  },
];
