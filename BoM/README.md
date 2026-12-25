# Bill of materials

Quantities are targets. Update the table with exact variants, supplier links, costs and measured masses as parts are selected.

| Item | Target | Status | Next check |
| --- | ---: | --- | --- |
| SO-101 follower arm | 1 | Assembled per operator, 2026-12-21. [Joint limits and offsets](../ledger.md#so-101-follower-calibration) verified after power cycle | Record assembled mass and mounting dimensions |
| [Follower electronics kit](https://www.amazon.com/dp/B0GH35175P) | 1 | Six 12 V Feetech STS3215 servos ([C018](https://www.feetechrc.com/Data/feetechrc/upload/file/20240507/6385067068652648096680943.pdf) label reported), USB serial board and 12 V / 5 A supply. IDs 1–6 calibrated at 1 Mbit/s. Unloaded gripper test passed | Investigate [two drops on torque release](../ledger.md#so-101-box-3) and verify stopping under restraint before further powered travel |
| Arducam B0033 OV5647 (UC-346 marking) | 1 | Operator ASIN B012V1HEP4 | Verify 21 × 12.5 mm hole spacing, focus and field of view |
| [B0033 bolt-on bracket](../embedded/so-101/arducam/README.md) | 1 | V3 official mount remix, unprinted | Dry fit and measure camera pose |
| Wrist screws and nuts | 2 pairs | V3 M3 × 8 mm (heads ≤5.3 mm) | Check motor clearance |
| Camera screws, nuts, washers and 3 mm spacers | 4 sets | Proposed M2 × 12 mm | Confirm PCB support |
| CSI cable to Pi | 1 | Estimate 1 m, Pi model pending | Check full travel and video stability |
| Mothership hexacopter | 1 | To source | Evaluate payload with arm, mount, power and compute included |
| [Whoosh scout](../docs/Whoosh.md) | ≥3 | Operator identified [Air65 II](https://betafpv.com/products/air65-ii-brushless-whoop-quadcopter), AIR65 R label. Racing reference 65 mm, 17.7 g nominal, C03, GF 1207 three-blade props | Verify actual camera angle, geometry, mass and video capture |

Track mounts, batteries, compute and other supporting parts separately once selected.

### Whoosh communications

One RadioMaster Ranger Nano reported by operator. ESP32 application strings
identify ExpressLRS 3.3.1 2.4 GHz TX. [USB discovery](../docs/Whoosh.md#radiomaster-ranger-nano)
verified at 115200 baud with the module remapped to USB. Paired to AIR65 R with two-way telemetry verified. Receiver version unknown.
