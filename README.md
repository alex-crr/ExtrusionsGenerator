# Aluminium Extrusions

Fusion add-in that inserts 20-, 30-, and 40-series aluminium extrusions as new components, extruded to the length you enter.

## Usage

1. In the **Design** workspace, open **SOLID > CREATE** and click **Aluminum Extrusion** (next to Pipe).
2. Pick the **Series** and **Profile**:
   - **2020** (20 mm pitch, Slot 6): `2020`, `2040`, `2060`, `2080`, `4040`, `C4080`
   - **3030** (30 mm pitch, Slot 8): `3030`, `3060`, `3090`, `6060`
   - **4040** (40 mm pitch, Slot 10): `4040`, `4080`, `40120`, `8080`
3. Enter the **Length** in mm and click **OK**.

The add-in creates a component named `<series>_<profile>_<length mm>`, imports the profile sketch, extrudes it, assigns the Fusion "Aluminum" material, and groups the steps in the timeline.

## Limits

- Profiles are nominal-geometry DXFs, centred on the component origin. Check them against your supplier's drawing for tight-fit work.

## Install from source

Copy this folder into Fusion's `API/AddIns` directory, then run **Extrusions** from **UTILITIES > Add-Ins**.

## Support

Open an issue at https://github.com/alex-crr/ExtrusionsGenerator/issues.
