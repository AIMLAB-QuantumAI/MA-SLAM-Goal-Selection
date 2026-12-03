## PDF page 1

WiSER-X: Wireless Signals-based Efficient Decentralized Multi-Robot
Exploration without Explicit Information Exchange
Ninad Jadhav, Meghna Behari, Robert J. Wood, and Stephanie Gil
Probabilistic data 
association filter
Servo + Antennas 
connected to WiFi 
card
LiDAR
Ultra-Wide 
Band Module
Signal multipath profile 
(relative azimuth bearing)
Emulating a virtual 
antenna array
Range estimation
Gating
Measurement 
Likelihood
Relative position 
estimate
Wireless signal-based onboard sensing
B
A
Decentralized exploration of unknown environment
Custom 
ROS 
message
Mapping and relative sensing
C
-180
180
Angle (degrees)
D
Position tracking via HGrid
Utility updates to guide frontier selection
l
b
l
b
2*r
2*r
v1
v2
v3
frontier 1
frontier 2
Weighted 
average
Robot 1
Robot 3
Robot 2
Robot 2
Robot 1
Robot 3
Robot 2
Fig. 1: Schematic of the WiSER-X algorithm. (A) Shows an example environment for exploration. (B) Each robot estimates inter-robot
relative positions using onboard wireless signal-based sensors; the yellow arc indicates the signal multipath directions in the angle-of-arrival
profile used for bearing estimation. (C) Illustrates how each robot maps its surroundings using LiDAR while exchanging ping packets
with neighbors to estimate relative positions. (D) The HGrid structured used for storing the position estimates locally on each robot.
The relative position information around a robot’s local frontiers enables utility update based on information gain computed a different
viewpoints resulting in next frontier selection that minimizes coverage overlaps.
Abstract— We present WiSER-X (Wireless Signal-based Effi-
cient multi-Robot eXploration), a fully decentralized algorithm
that enables a team of autonomous robots to coordinate the
exploration of unknown environments under severe commu-
nication limitations, using only signal ping packets. WiSER-
X uses inter-robot relative position estimates, obtained from
onboard wireless signal–based sensors, to guide local explo-
ration decisions and minimize redundant coverage, resulting
in global coordination from local sensing and decision-making.
The algorithm supports asynchronous exploration termination
without requiring a shared global map, adapts to heterogeneous
robot behaviors, and remains robust to complete robot failures
while ensuring full coverage. Simulation results show that
WiSER-X achieves 58% less overlap than a zero-information-
sharing baseline and only 23% more overlap than a full-
information-sharing baseline. Hardware experiments further
validate the feasibility of WiSER-X using full onboard sensing.
Github link: https://anonymous.4open.science/r/wiserx explore-907D
I. INTRODUCTION
Decentralized coordination among autonomous mobile
robots enables faster and more resilient exploration of un-
known environments. The efficiency of such coordination
often depends on explicit communication i.e., inter-robot
*Authors are affiliated with the John A. Paulson School of Engineering and
Applied Sciences, Harvard University, Cambridge, MA 02138, USA. We gratefully
acknowledge funding support through Project CETI and NSF CAREER grant CNS-
2114733. We thank Hammad Izhar for designing the servo mounts.
information exchange, including local maps, shared land-
marks, and relative pose estimates. However, this exchange is
frequently constrained by limited communication bandwidth,
non-line-of-sight (NLOS) conditions, and the computational
constraints associated with size, weight, and power limita-
tions of physical robots.
Prior work has made notable progress in addressing the
coordination limitations by introducing strategies such as:
(1) leveraging prior centralized knowledge to assign robots
to specific regions before deployment [1], (2) exchanging
post-processed data, such as sparse environmental features,
to infer shared coverage areas [2], and (3) enforcing periodic
rendezvous [3], such as surfacing for communication or
GPS updates during underwater missions [4]. However, these
methods often restrict real-time adaptation to heterogeneous
robot performance or failures and can extend mission du-
ration due to the required rendezvous. Ideally, robots could
estimate each other’s coverage in real time without explicit
communication, thereby eliminating high-bandwidth com-
munication requirements for coordination. Such a system
would also naturally adapt the exploration workload to
individual robot capabilities, improving resilience.
We present WiSER-X, a decentralized coordination al-
arXiv:2412.19876v2  [cs.RO]  4 Dec 2025


## PDF page 2

gorithm that enhances robots’ local frontier-based explo-
ration [5] by incorporating relative position estimates of
other robots obtained locally (Fig. 1). The overarching
problem entails biasing the local exploration strategy of
each robot to minimize exploration redundancy. We do so by
calculating the information gain of a robots’ local frontiers
while considering potential coverage overlaps based on the
relative positions of the neighboring robots. However, to
successfully execute WiSER-X as a decentralized algorithm
under communication limitations, we need to address the
following key challenges:
• Local estimation of relative positions: Under communi-
cation limitations, we derive these relative estimates just
from wireless signal pings. The key insight lies in exploit-
ing implicit information— the physical properties of wire-
less signals such as time-of-flight and phase—to derive
range and bearing (Fig. 1B). These principles are broadly
applicable across modalities, including acoustic sensing
for underwater environments [6] and radio-frequency (RF)
methods such as WiFi and Ultra-Wideband (UWB) [7].
Importantly, signal pings needed to obtain these mea-
surements between robots are much more lightweight,
typically requiring 64 kB/s (sending approximately 100
ping packets/sec) [8], can traverse longer distances, and
through occlusions. To accurately estimate positions from
noisy onboard range and bearing measurements, we use a
Probabilistic Data Association Filter (PDAF) [9]. WiSER-
X also adjusts the weight of a neighboring robot’s coverage
overlap at a frontier based on the certainty of their relative
position estimates.
• Exploration termination: During exploration, robots still
need to know when to stop without accessing shared
map and covering already explored areas. To address this,
robots’ maintain a history of the relative positions locally
in an HGrid, a quadtree like data structure (Fig. 1D),
enabling them to track the neighboring robots relative
positions and infer overall coverage. Once a robot locally
estimates that the environment is sufficiently explored
at the global scale, it chooses to visit only those local
frontier’s where the overlap is below a certain threshold;
otherwise they are marked as invalid and no longer a
candidate for exploration.
• Adapting to Heterogeneity and Failures: WiSER-X also
adapts to real-time heterogeneity in robot behavior such as
complete failures, minimizing loss of coverage.
We validate our method through extensive simulations and
hardware experiments, demonstrating that by relying only
on implicit communication, WiSER-X (1) reduces coverage
overlap compared to baseline exploration method, (2) faster
completion, and (3) effective adaptation to heterogeneous
robot behaviors, minimizing missed areas in event of com-
plete failures. Our hardware experiments demonstrate the
real-time performance of WiSER-X on mobile ground robots
with all onboard sensing.
II. RELATED WORK
Numerous strategies have been proposed to improve explo-
ration of unknown environments using single or multi-robot
systems [10], [11]. Decentralized multi-robot exploration
typically requires substantial data exchange, including map
updates, sensor data, trajectories, or positions within a com-
mon reference frame [12]. Reducing this explicit communi-
cation has become a major research focus, with approaches
such as map data compression [13], [14], limiting the number
of communicating robots [15], enabling data sharing only in
close proximity [16], [17], or designating specific robots to
maintain network connectivity [18]. Intermittent rendezvous,
where robots periodically meet to exchange information,
is another common strategy [19]–[21]. However, all these
methods rely on some level of explicit information exchange,
can be infeasible in bandwidth-constrained environments
and is prone to perceptual aliasing. Despite advances in
reducing the communication load, there remains limited
research on fully decentralized exploration methods that
exploit low-bandwidth implicit information. Although some
works update the belief state of individual robots to guide
exploration [22], [23], they still depend on communica-
tion rendezvous, shared coordinate frame, or centralized
“auction”-based coordination [24]. To address such con-
straints, several approaches employ implicit information such
as incorporating optical cues of relative position into robot
coordination strategies. Optical wireless communication has
been used for position coordination [25], [26], while IR and
UV LEDs support robot identification and localization [27],
[28]. However, these methods depend on line-of-sight.
Another key challenge in decentralized multi-robot explo-
ration of unknown environments is adapting to heterogene-
ity, including differences in dynamics, sensing capabilities,
and potential failures. Methods that pre-assign exploration
regions [29], [30] lack flexibility in fully unknown envi-
ronments due to dependence on prior structural knowledge.
Many approaches addressing heterogeneity or failures still
rely on centralized control [31], [32] or periodic explicit
communication [33], [34].
Our method achieves coordinated exploration using only
implicit communication while achieving adaptive behavior,
by leveraging onboard sensing that employs wireless signal
pings to locally estimate relative positions of neighboring
robots. The use of wireless signal–based sensing in robotics,
for example using radio frequency (RF) signals [35]–[40]
and acoustic signals [41], [42], has expanded rapidly in
recent years. Recent studies further fuse such sensors to
improve relative pose estimation in communication-limited
settings [43]–[45]. We demonstrate that integrating these
local position estimates into a decentralized frontier-based
exploration framework can enable efficient, low-redundancy
exploration, achieving global coordination from local infor-
mation, without explicit information exchange.
III. PROBLEM
We consider a team R of n homogeneous mobile robots
exploring an unknown, bounded 2D environment with known


## PDF page 3

dimensions of its outer boundary. Each robot i ∈R is
equipped with a finite-range 360◦LiDAR that has a scan
radius r, to map the geometric structure of the environment,
represented as a 2D local occupancy grid map M ⊂R2. A
robot uses its local SLAM and frontier-based algorithm for
exploration. Given the local map Mi, Fi denotes the set of
all frontiers, the boundary of the known and unknown space
in Mi [46], generated by robot i at time t. Fi[k] ⊂Rl×2
denotes the kth frontier consisting of l grid cells.
Robots compute a scalar utility value of the kth frontier
in Fi based on (1) information gain IFi[k]
v
, which is a
function of unexplored cells within radius r from a grid cell
v (e.g., the center) on a frontier, and (2) the navigation cost
CFi[k], defined as the path length between the robot’s current
position and the center grid cell of the frontier. UFi[k] denotes
the utility of Fi[k], representing information gained per unit
navigation cost [47]. Ui denotes the set of utilities for all
frontiers in Fi at a given timestep.
The autonomous robot team’s operation is decentralized,
without access to a shared map. Given the communication
bandwidth constraints (64 kB/s), the robots cannot rely on
real-time inter-robot communication of data such as map
updates. Each robot relies solely on the information collected
from its onboard sensors and maintains a local coordinate
frame. Robots independently use local path planers for
navigation and collision avoidance. A robot can also locally
measure the relative range and bearing to other robots,
derived from the signal pings. Thus, any robot i ∈R can
obtain relative measurements ˆxij to all other robots in its
neighborhood Ni = {j|j ∈R, j̸ = i}.
We formalize this problem of achieving coordinated explo-
ration, given the limited capabilities of the robots, as follows:
Problem Statement. Given the availability of only locally
computed inter-robot measurements, develop a frontier-based
algorithm such that at every timestep t ∈{0 . . . T }, where
T denotes total exploration duration, robot i ∈R navigates
to a frontier Fi[k∗] in Mi that has the least overlap with
the explored region of other robots j ∈Ni
Solving this problem successfully requires addressing the
following three challenges as robots can only rely on implicit
communication and do not share any other information.
Challenge 1 Robot i needs to estimate relative positions
ˆxij for all robots j ∈Ni in real-time, in presence of
occlusions and beyond visual line-of-sight, by integrating
range and bearing measurements obtained from onboard
wireless signal-based sensors.
Addressing this challenge enables robot i to evaluate
coverage overlaps when robot j’s relative positions are in
proximity of the robot i’s kth frontier Fi[k]. Eventually,
the robot team needs to stop when the environment is
fully explored i.e., when there are no frontiers left globally.
Because robots do not have access to a shared map that tracks
global frontiers, robot i does not have a direct estimate of
how much of the environment has been collectively explored
by the team at any given timestep.
Challenge 2 Each robot i in the team needs to asyn-
chronously determine when to terminate exploration, using
Algorithm 1: Frontier Exploration Algorithm
Require:
Local frontier set Fi of robot i
Bearing measurements Φ (Angle-of-Arrival profile)
Distance measurements D (from range sensor)
Current position estimate ˆxij(t) of closest robot j ∈Ni
while Selecting Next Frontier do
ˆ
Zij(t) ←[AverageDist(D), Φ]
ˆxij ←PDAF( ˆ
Zj(t))
▷See Section IV-C
InsertInHgrid(ˆxij)
occ-per ←HGrid occupancy percentage
for k = 0 to |Fi| do
UFi[k] = 0
for each viewpoint xFi[k]
v
do
ˆXFi[k]
v
←RetrieveFromHGrid(xFi[k]
v
)
IFi[k]
v
←InformationGain
▷Eqn: 4
CFi[k] ←Path length from local planner
U Fi[k]
i
= max(IFi[k]
v
/CFi[k], U Fi[k]
i
)
end for
if occ-per>Soft Thresh&L(.)/S(.))>0.9 then
Remove Fi[k] from Fi
else
Ui = [Ui, U Fi[k]
i
]
end if
end for
Terminate exploration if |Fi| == 0 else
Visit next frontier Fi[k∗] such that U Fi[k]
i
= max(Ui)
end while
only its local information, by estimating total coverage of
the environment.
This essentially prevents a robot from exploring the entire
environment before terminating exploration and ensures that
robots successfully map only a portion of the environment
during normal operation. However, beyond normal operation,
a situation may arise that would lead to heterogeneity in
robot behavior. We specifically look at two heterogeneous
behaviors in the team: i) varying speed of robots during
exploration that can result from navigation challenges, and
ii) complete failure of a robot leading to loss of it map data.
We summarize this challenge as follows:
Challenge 3 Under heterogeneous robot behaviors or fail-
ures, the robot team should dynamically adapt to ensure that
the environment is fully explored.
IV. APPROACH
This section outlines our approach to address the problem
outlined in Section
III. In Section IV-A, we assume that
any robot i ∈R can locally estimate relative position
estimates ˆxij for j ∈Ni. We then explain how each robot
updates frontier information gain given these relative position
estimates, leverages HGrid, a quadtree-like data structure
for efficient storage and retrieval, and achieve asynchronous
exploration termination. Section IV-B explains how the team


## PDF page 4

achieves full exploration while accounting for behavioral het-
erogeneity. Section IV-C describes how the relative position
estimates ˆxij are obtained on real robots using just wireless
signal pings.
Relative position of 
neighboring robot
Viewpoint on 
Robot i’s frontier
Legend
Frontier k
Frontier 
k+1
All relative 
position 
estimates 
near 
viewpoint
Fig. 2: Schematic showing information gain computation
A.
WiSER-X Algorithm For Exploration
WiSER-X uses a frontier-based approach (Algorithm 1) as
a local exploration algorithm for each robot. We follow the
approach in [48] when processing a frontier. Large frontiers,
greater than LiDAR scan range r in our case, are split
into smaller segments along their principle axis obtained
using Principal Component Analysis. To improve frontier
selection, the utility is computed at three distinct grid cells
i.e. viewpoints on the frontier, corresponding to its center and
the two extremes. xFi[k]
v
denotes the position of the viewpoint
v on Fi[k]. At each timestep t, robot i calculates the utility
UFi[k] of all frontiers in its local map Mi while accounting
for overlaps based on the estimated positions ˆxij.
1) Information Gain Computation: For a robot i’s map,
let xFi[k]
v
denote the position of viewpoint v on frontier Fi[k].
EFi[k]
v
denotes the set of unexplored grid cells c within
distance Dvc ≤r around v such that Dvc = ||xFi[k]
v
−
xFi[k]
vc
||2 where xFi[k]
vc
corresponds to the position of the grid
cell c. EFi[k]
v
basically denotes the new area that robot i
would explore if it chooses to visit the frontier Fi[k]. We
follow the development in [49] and compute a grid cell’s
information using the sigmoid function S(.) that reduces the
information gain for cells farther away, essentially capturing
the uncertainty in LiDAR range sensor measurements.
S(xFi[k]
v
, xFi[k]
vc
) =
1
1 + e(Dvc−κ1)/κ2
(1)
where, κ1 controls the midpoint and κ2 controls the steepness
of the curve, favoring closer cells but permitting distant cells
to contribute as well. When deciding which frontier to visit
next, robot i queries its local HGrid to find relative positions
ˆxij. These positions correspond to those of another robot j
in robot i’s neighborhood Ni that would indicate potential
overlap with the unexplored area around viewpoint v of robot
i’s frontier Fi[k] (See Fig. 2). Thus, ˆXFi[k]
v
denotes this set
of ˆxij around v such that ||ˆxij −xFi[k]
v
|| ≤2r. We estimate
the information loss L(.) for a grid cell as follows:
L( ˆXFi[k]
v
, xFi[k]
vc
) =
X
ˆxij∈ˆ
X
Fi[k]
v
min(1, 1/Tr[Σ(ˆxij)]) · S(ˆxij, xFi[k]
vc
)
(2)
Here S(.) uses ˆDjc = ||ˆxij −xFi[k]
vc
|| i.e., computing the
information gain at grid cell c for neighboring robot j;
min(1, 1/Tr[Σ(ˆxij)]) scales it using the trace of covari-
ance Σ for the position estimate ˆxij accrued over robot
i’s estimated trajectory. Intuitively, Tr[Σ(ˆxij)]) scales down
the information loss when the uncertainty of ˆxij is higher.
Equation (2) thus computes the overlap around Fi[k] based
on the accuracy of the relative position estimate. To factor
in the latest position of the closest robot j in the choice of
robot i’s frontier selection, we define β as follows:
β = log10(min(||ˆxij(t) −xFi[k]
v
||2))
(3)
where ˆxij(t) denotes the relative position of any neighboring
robot j that is closest to the viewpoint position xFi[k]
v
at
current timestep t. The total information gain IFi[k]
v
at the
viewpoint v is given by:
IFi[k]
v
=β
X
c∈E
Fi[k]
v
max(0,S(xFi[k]
v
, xFi[k]
vc
)−L( ˆXFi[k]
v
,xFi[k]
vc
)) (4)
The max function ensures that the information gain per grid
cell is non-negative and lower bounded to 0. β scales the
net information gain based on the proximity of the nearest
neighboring robot j to viewpoint v, thereby incentivizing
the robots to spread out. CFi[k] denotes the navigation cost
corresponding to the actual path length between the robot’s
current position xi and the frontier center, as computed by
the local path planner. We note that the difference between
path length to different viewpoints is trivial and hence not
computed separately. IFi[k]
v
/CFi[k] denotes the utility for a
viewpoint and the maximum value among all viewpoint
utilities is assigned to UFi[k]. Robot i computes UFi[k] for all
frontiers in Fi and navigates to the frontier with the highest
utility. In order to avoid oscillatory behavior, where a robot
might move back-and-forth between two frontiers of similar
utility, WiSER-X ensures that the robot commits to its chosen
frontier until it is at least halfway to said frontier, based on
the path length. Only at this point does the robot reevaluate
the utility of all the frontiers generated in the current timestep
and change the target frontier if required.
2) HGrid operations: Robot i stores its own position xi,
the estimated position of neighboring robots ˆxij, and the
trace of the covariance matrix Tr[Σ(ˆxij)], which represents
the uncertainty of the estimated positions. These observations
are collected over the duration of exploration and stored in
the HGrid, a discretized representation of the environment
local to each robot and has a structure similar to a quadtree
to enable information retrieval, such as ˆXFi[k]
v
, in O(log N)
time [50]. Each HGrid cell has dimensions equivalent to
twice the sensor range r (see Fig 1).
A robot’s HGrid cell represents a local record of coverage
and maintains the count of how many times it had been
visited by itself or other robots. An HGrid-cell is marked
as filled once the count exceeds a user-defined threshold,
indicating that the area had been sufficiently covered.
3)
Exploration termination: As the robot team’s collec-
tive coverage of the environment increases, the information


## PDF page 5

(a) Simulation: Coverage Overlap
(b) Simulation: Exploration Termination
(c) Simulation: WiSER-X Exploration Termination
Time Elapsed (seconds)
Time Elapsed (seconds)
Total Map Coverage (%)
Coverage overlap (%)
Total Map Coverage (%)
Total Map Coverage (%)
Baseline-1
WiSER-X
Baseline-2
Baseline-1
WiSER-X
Baseline-2
Average Exploration
Observed Coverage (%) on Termination
Expected Coverage (%) on Termination
Termination Coverage Std Dev
Fig. 3: Simulation results that demonstrate performance of our algorithm against two baselines (no-information sharing baseline-1 and
all-information sharing baseline-2). For the baseline algorithms, termination occurs when the merged map reached 95% coverage. WiSER-
X automatically triggers exploration termination when no valid frontiers are left. Plot (c) shows results for WiSER-X over 20 trials of
simulation. Total map coverage is obtained from the map-merging Oracle and is used only for evaluation in case of WiSER-X algorithm.
Baseline-3
WiSER-X
Total Map Coverage (%)
Total Map Coverage (%)
Time Elapsed (seconds)
Time Elapsed (seconds)
(a) Simulation: Constrained Navigation
(b) Simulation: Complete Failure 
Fig. 4: Simulation results for heterogeneous performance scenarios over 20 trials for each scenario. a) Shows map coverage over
time for WiSER-X and Divide-and-Conquer Baseline-3 for one slow moving robot to emulate heterogeneous behavior resulting from
challenging navigation. WiSER-X reduces average termination time by 140 seconds (34%) while maintaining the same total coverage of
the environment. b) Aggregate results and instance of simulation showing map coverage at termination time for WiSER-X after after a
randomly chosen robot fails (loss of all map data from that robot, indicated in red in the images). After incorporating recovery behavior,
WiSER-X enables other robots in the team to remap the area.
gain of a robot i’s frontiers gradually decreases. Using its
HGrid, robot i continuously updates its coverage estimation
of the environment. We define invalid frontiers as those
for which the percentage of information loss (Eqn. 2) over
information gain (without considering any overlaps, obtained
by setting L(.) = 0 in Eqn. 4) is greater than 90%. WiSER-X
triggers the termination behavior by setting a soft threshold
limit on the HGrid’s occupancy. When the occupancy reaches
the soft threshold, robot i disregards invalid frontiers and
terminates exploration asynchronously if no valid frontiers
are generated in the current timestep. This behavior ensures
that robots do not stop prematurely.
B. Adapting to heterogeneous behaviors of robots
We consider two heterogeneous behaviors for the robots.
The first scenario involves varying the exploration speed
where some robots explore the environment faster than
others. It simulates a scenario where some robots may end up
in areas of the environment that make navigation more chal-
lenging. WiSER-X automatically addresses such behavior by
directing the faster robots to cover more area, compensating
for the reduced performance of the slow robots.
The second scenario simulates complete failure of a robot,
resulting in the loss of access to its local map for the areas
it has covered. This necessitates that the rest of the robots
in the team re-explore the areas covered by the failed robot
to ensure complete exploration of the environment. τij ∈
[0, 1] indicates whether robot i detects that any robot j ∈Ni
has failed (0) or is functional (1). We assume that when
a robot j fails, robot i can no longer obtain ping packets
from it and thus asynchronously sets τij = 0. Given the
relative position ˆxij of robot j, the function T(.) maps it
to τij. As τij is maintained as a pointer this operation is
executed in O(1). We thus enable the re-exploration behavior
by updating equation (2) as follows:
L( ˆXFi[k]
v
, xFi[k]
vc
) =
X
ˆxij∈ˆ
X
Fi[k]
v
T(ˆxij) · min(1, 1/Tr[Σ(ˆxij)]) · S(ˆxij, xFi[k]
vc
)
(5)
Thus, when the robot i computes the set of frontiers Fi in
the next timestep, it disregards any information loss due to
the failed robot j and enables “re-exploration” of the areas
robot j visited prior.
C. Relative Positions using onboard sensing
Previous sections assume that the robots can locally obtain
relative positions ˆxij. In this section we discuss how to obtain
we demonstrate our algorithm on real hardware using RF
signals using ˆxij from noisy measurements. Specifically, we
use the physical properties of signals emitted by commodity
hardware such as WiFi cards and Ultra-wide band modules
(UWB) to estimate ˆxij. Robot i fuses data from its single
onboard UWB sensor (estimating the range from signal time-
of-flight) and the WSR toolbox [51] that uses WiFi (using
signal phase to estimate bearing).


## PDF page 6

1) Range estimation: We use the opensource code [52] to
obtain range measurements from the UWB module.
2) Bearing estimation: The WSR Toolbox uses the rel-
ative signal phase data between two receiving antennas
connected to a WiFi card to eliminate phase noise due to
carrier frequency offset [8]. It emulates a “virtual antenna
array” which captures all signal paths transmitted between
robots. To enable emulation of this virtual antenna array,
the two-antenna setup is deployed on a servo that rotates
back-and-forth, obtaining an Angle-of-Arrival (AOA) profile
measurement every three seconds onboard the robot
(Fig.
1B) . The AOA profile captures all signal paths; only one
corresponds to the true bearing while other measurements
correspond to signal multipaths, the reflected and attenuated
paths as the signals propagate through the environment [53].
The WSR toolbox returns top N peak angles which are at
least 10% of the strongest peak in the AOA profile
3) Estimation of relative position: The top N peak re-
turned by the WSR Toolbox, along with the average range
measurement from UWB are combined to form a set of
measurement inputs ˆ
Zij(t). We use the PDAF [9] for con-
tinuous estimation of ˆxij using ˆ
Zij(t) and briefly summa-
rize its implementation. PDAF follows the Kalman Filter
(KF) predict and update loop while also accounting for
ambiguity in measurements, for example, signal multipath
angles in our bearing measurements. For each range and
bearing measurement pair in ˆ
Zij(t), PDAF computes the
Mahalanobis distance of the residual error and uses a gating
threshold value of 95% to reject measurements that are more
likely to be from multipaths. It assigns a likelihood to the
rest of the measurements based on how well they match
the predicted location of the target. The filter then uses a
weighted combination of all valid measurements and uses the
KF update to estimate the position of robot j. Our opensource
code provides complete implementation for reproducibility.
Thus, by leveraging inter-robot onboard relative position
estimates using the physical properties of wireless signals,
our algorithm allows for coordination between robots without
requiring explicit information exchange.
V. RESULTS
We first validate WiSER-X through extensive simulation
experiments and compare its performance against three base-
line algorithms. Next, we conduct hardware experiments
that demonstrate decentralized exploration using two mobile
ground robots with all onboard sensing.
A. Evaluation metrics
We evaluate the performance of our algorithm and com-
parison baselines using a global map-merging oracle ROS
package [54] and the following metrics:
• Coverage overlap: The overlap between individual robot
maps is measured to evaluate the algorithm’s effectiveness
in reducing redundancy.
• Termination time: The evaluation focuses on how quickly
and consistently the algorithm enables asynchronous ter-
mination of exploration.
End-to-end experiment
Start
Mid
End
Merged map
Robot-1 Local map
Robot-2 Local map
40
80
0
20
40
60
0
60
20
80
100
Robot-1 hgrid
Robot-2’s estimated 
positions
80
0
20
40
60
0
60
20
80
100
40
Robot-1’s estimated 
positions
Robot-2 hgrid
Fig. 5: Qualitative results for a trial of the end-to-end hardware
experiment showing the state of the exploration at three instances.
• Heterogeneity in robot behavior: We test the algorithm’s
robustness in scenarios pertaining to variability in the
robot team’s performance by simulating complete failure
of a robot and reducing its speed to emulate constrained
navigation.
B. Simulation Experiments
1) Environment: Our Gazebo simulations used a 1600
m2 cluttered office environment with three ground robots,
each equipped with an on-board LiDAR. Each robot was
initialized at random locations throughout the environment.
WiSER-X is implemented on top of the C++ explore-lite [54]
package. For the WiSER-X algorithm, we generated noisy
range and AOA estimates using the true positions of the
robots with added noise. We added a zero mean Gaussian
noise and stddev of 10 cm for range measurements and 5
degrees for bearing measurements [21]. Our user defined
threshold to mark an HGrid-cell as filled is set to three to
account for any spurious observations of relative positions.
We conduct 20 trials for each evaluation scenario.
2) Comparison baselines:
• Baseline-1: Independent Exploration: A frontier-based
exploration algorithm based on the explore-lite pack-
age [54]. In this baseline, each robot selects frontiers, with-
out considering the relative position of other robots. This
represents a zero-information-sharing exploration strategy.
• Baseline-2:
Full
Information
Exchange:
A
global
frontier-based algorithm using the Rapidly-Exploring Ran-
dom Tree (RRT)-exploration package [55]. This package
employs RRT [56], incrementally building a tree from a
starting point by randomly sampling points in the space


## PDF page 7

Heterogeneity (Failure) experiment
Start
Mid
End
Merged map
Failure triggered
Robot -1 Local map
Robot -2 Local map
40
80
0
20
40
60
0
60
20
80
100
40
80
0
20
40
60
0
60
20
80
100
Robot-1 hgrid
Robot-2 hgrid
Fig. 6: Qualitative results for a trial of complete failure scenario
demonstrating the remapping behavior.
and expanding the tree towards those points, favoring
high-utility goal points. A global “assigner” node allocates
frontiers to robots as an oracle system, representing a full-
information-sharing exploration strategy.
• Baseline-3: Divide-and-Conquer: Each robot is assigned
a specific area to map and end exploration once that area is
completely explored. This baseline is only used to evaluate
heterogeneous robot behaviors.
For Baseline-1 and 2, the map-merging oracle is used to
terminate exploration, enacted at approximately 95% com-
pletion of overall exploration. WiSER-X performed termina-
tion independently for each robot without this central server
involvement, as described in IV-A.3.
3) Coverage overlap and termination time: Coverage
overlap. As shown in Figure 3 (a), WiSER-X reduces the
mean coverage overlap at the end of exploration by 58%
compared to the zero-information-sharing Baseline-1 and
only 23% more overlap than the full-information-sharing
Baseline-2. Termination time. Figure 3 (b) shows that
WiSER-X terminates, on average over 20 trials, 1.65X faster
than Baseline-1 in simulation, saving approximately 34%
time. Although both algorithms terminate after Baseline-2,
WiSER-X takes 22% longer while Baseline-2 takes 56%
longer. Figure 3 (c) illustrates WiSER-X’s exploration ter-
mination time. The graph shows that, the algorithm enables
robots to asynchronously terminate exploration, on average,
at 93% total map coverage (3.6% standard deviation) in
approximately 365 seconds (77.5 second standard deviation).
4) Heterogeneity in robot behavior: To simulate con-
strained navigation, one of the three robots was assigned
a slower speed, reducing its coverage and increasing total
exploration time (Figure 4a). WiSER-X compensates auto-
matically by allowing faster robots to cover more ground,
reducing average termination time across 20 trials by 34%
(mean of 140 seconds with a std dev of 9 seconds).
A second scenario simulated complete robot failure. One
robot was randomly disabled after 50–70% of total explo-
ration (based on the map-merger oracle). This timing allowed
for a clear observation of the WiSER-X algorithm with and
without remapping behavior. In this failure scenario, WiSER-
X successfully recovers approximately 10%, (with a 4.25%
std dev), of the map that otherwise would have been lost due
to a robot’s failure. WiSER-X’s implicit coordination allows
for dynamic adaptation to robot failures and reallocation
of exploration tasks in real time. Figure 4(b) shows the
aggregate results for this scenario.
C. Hardware Experiments
We conducted hardware experiments in a 70 m2 indoor
environment (Figure 1) using two customized TurtleBots
equipped with UP-Squared compute boards. Each robot
uses the GMapping SLAM algorithm [57] and the TEB
planner [58] for local navigation. Range and AOA profile
measurements were obtained from Qorvo DWM1001-DEV
UWB modules and a WiFi-based WSR toolbox, respectively.
The UWB module streamed range estimates at 10 Hz,
while the WSR toolbox processed approximately 100 ping
packets in total collected over a three second sampling
window, simultaneously yielding an updated AOA profile
every two seconds via a sliding-window approach. All sens-
ing, measurement generation, and SLAM computations were
performed onboard, whereas the WiSER-X algorithm was
executed offboard in realtime to simplify evaluation. The
map-merging oracle was used only for evaluation, and robots
did not use the merged-map to coordinate their exploration.
These experiments evaluate WiSER-X for each of the
following scenarios - End-to-End experiment with all on-
board sensing, heterogeneity in navigation, and complete
failure of a robot. Figure
5 shows qualitative results for
a single trial of the end-to-end scenario where each robot
has approximately covered half of the environment. An
example of the complete failure scenario is shown in Figure 6
where robot-1 remaps the area explored by robot-2 when a
complete failure is detected (no ping packets received from
robot-2). Figure 7 shows the aggregate results across three
trials for each of these scenarios. The first row compares
overlap between the local maps of the robots and the second
row shows the exploration duration. WiSER-X minimizes
overlap during the end-to-end experiment and is able to
adapt the exploration strategy of individual robots to address
heterogeneous performance.
VI. CONCLUSION
This paper demonstrates that wireless signal sensing can
induce global coordination behaviors through entirely local,
onboard algorithms without explicit information exchange.
By extracting relative position information directly from
signal ping packets, robots can coordinate effectively without


## PDF page 8

End-to-end experiment
Constrained navigation
Complete Failure
Robot-1
Oracle map-merger
Robot-2
Legend
Robot-1
Oracle map-merger
Robot-2
Legend
Robot-1
Oracle map-merger
Robot-2
Legend
Failure 
triggered
Lower is better
Lower is better
Higher is better beyond 
this point as it indicates 
remapping.
Fig. 7: Results for hardware experiments with all onboard sensing, aggregated over three trials for each scenario. For the end-to-end
experiment both robots continuously map the environment. During constrained navigation, robot-2 moves slower than robot-1, while
complete failure simulates a failure scenario leading to all loss of data for robot-2.
sharing maps or other high-bandwidth data. This capabil-
ity enables efficient multi-robot exploration in bandwidth-
constrained environments, where each robot relies solely on
local sensing over ping packets for coordination. Future work
will extend WiSER-X to scenarios with intermittent commu-
nication, underwater acoustic sensing, and exploration tasks
that incorporate imperfect prior maps, such as floor plans.
REFERENCES
[1] K. M. Wurm, C. Stachniss, and W. Burgard, “Coordinated multi-
robot exploration using a segmentation of the environment,” IEEE/RSJ
International Conference on Intelligent Robots and Systems, 2008.
[2] D. Vielfaure, S. Arseneault, P.-Y. Lajoie, and G. Beltrame, “DORA:
distributed online risk-aware explorer,” 2022 International Conference
on Robotics and Automation (ICRA), pp. 6919–6926, 2022.
[3] S. Choudhary, L. Carlone, C. Nieto-Granda, J. G. Rogers, H. I.
Christensen, and F. Dellaert, “Distributed mapping with privacy and
communication constraints: Lightweight algorithms and object-based
models,” The International Journal of Robotics Research, 2017.
[4] S. Kemna and G. S. Sukhatme, “Surfacing strategies for multi-
robot adaptive informative sampling with a surface-based data hub,”
OCEANS 2018 MTS/IEEE Charleston, pp. 1–10, 2018.
[5] B. Yamauchi, “A frontier-based approach for autonomous exploration,”
Proceedings 1997 IEEE International Symposium on Computational
Intelligence in Robotics and Automation CIRA’97., pp. 146–151, 1997.
[6] R. Diamant, H. P. Tan, and L. H.-J. Lampe, “LOS and NLOS
classification for underwater acoustic localization,” IEEE Transactions
on Mobile Computing, vol. 13, pp. 311–323, 2014.
[7] S. Gil, S. Kumar, D. Katabi, and D. Rus, “Adaptive communication
in multi-robot systems using directionality of signal strength,” The
International Journal of Robotics Research, vol. 34, 2015.
[8] S. Kumar, S. Gil, D. Katabi, and D. Rus, “Accurate indoor localization
with zero start-up cost,” in MobiCom ’14, 2014.
[9] Y. Bar-Shalom, F. Daum, and J. Huang, “The probabilistic data
association filter,” IEEE Control Systems Magazine, vol. 29, no. 6,
pp. 82–100, 2009.
[10] E. Sumer and H. Temeltas, “RRT based frontier point detection for
2d autonomous exploration,” in 2022 7th International Conference on
Robotics and Automation Engineering (ICRAE), 2022, pp. 305–311.
[11] Y. Tao, Y. Wu, B. Li, F. Cladera, A. Zhou, D. Thakur, and V. Kumar,
“Seer: Safe efficient exploration for aerial robots using learning to
predict information gain,” in 2023 IEEE International Conference on
Robotics and Automation (ICRA), 2023, pp. 1235–1241.
[12] D. Fox, J. Ko, K. Konolige, B. Limketkai, D. Schulz, and B. Stewart,
“Distributed multirobot exploration and mapping,” Proceedings of the
IEEE, vol. 94, no. 7, pp. 1325–1339, 2006.
[13] E. Psomiadis, D. Maity, and P. Tsiotras, “Communication-aware map
compression for online path-planning,” IEEE International Conference
on Robotics and Automation (ICRA), pp. 12 368–12 374, 2024.
[14] Y. Wu, Q. Gu, J. Yu, G. Ge, J. Wang, Q. Liao, C. Zhang, and Y. Wang,
“Mr-gmmexplore: Multi-robot exploration system in unknown envi-
ronments based on gaussian mixture model,” in IEEE International
Conference on Robotics and Biomimetics, 2022.
[15] V. Unhelkar and J. Shah, “ConTaCT: deciding to communicate during
time-critical collaborative tasks in unknown, deterministic domains,”
Proceedings of the AAAI Conference on Artificial Intelligence, 2016.
[16] M. Kulkarni, M. Dharmadhikari, M. Tranzatto, S. Zimmermann,
V. Reijgwart, P. De Petris, H. Nguyen, N. Khedekar, C. Papachristos,
L. Ott, R. Siegwart, M. Hutter, and K. Alexis, “Autonomous teamed
exploration of subterranean environments using legged and aerial
robots,” in 2022 International Conference on Robotics and Automation
(ICRA), 2022, pp. 3306–3313.
[17] F. Cladera, Z. Ravichandran, I. D. Miller, M. Ani Hsieh, C. J. Taylor,
and V. Kumar, “Enabling Large-scale Heterogeneous Collaboration
with Opportunistic Communications,” IEEE International Conference
on Robotics and Automation (ICRA), pp. 2610–2616, 2024.
[18] H. Jiang, Y. Chang, L. Yang, X. Liu, and Y. He, “Cooperative
exploration of heterogeneous uavs in mountainous environments by
constructing steady communication,” IEEE Robotics and Automation
Letters, vol. 8, no. 11, pp. 7249–7256, 2023.
[19] Y. Gao, Y. Wang, X. Zhong, T. Yang, M. Wang, Z. Xu, Y. Wang,
Y. Lin, C. Xu, and F. Gao, “Meeting-merging-mission: A multi-robot
coordinate framework for large-scale communication-limited explo-
ration,” in 2022 IEEE/RSJ International Conference on Intelligent
Robots and Systems (IROS), 2022, pp. 13 700–13 707.
[20] X. Yu and M. A. Hsieh, “Synthesis of a time-varying communication
network by robot teams with information propagation guarantees,”
IEEE Robotics and Automation Letters, vol. 5, no. 2, 2020.
[21] W. Wang, N. Jadhav, Vohs, Hughes, M. Mazumder, and S. Gil, “Active
rendezvous for multi-robot pose graph optimization using sensing over
wi-fi,” International Symposium on Robotics Research, 2019.
[22] L. Bramblett, S. Gao, and N. Bezzo, “Epistemic prediction and
planning with implicit coordination for multi-robot teams in commu-
nication restricted environments,” in IEEE International Conference
on Robotics and Automation (ICRA), 2023, pp. 5744–5750.
[23] L. Clark, J. Galante, B. Krishnamachari, and K. Psounis, “A queue-
stabilizing framework for networked multi-robot exploration,” IEEE
Robotics and Automation Letters, vol. 6, no. 2, pp. 2091–2098, 2021.


## PDF page 9

[24] A. Smith and G. Hollinger, “Distributed inference-based multi-robot
exploration,” Autonomous Robots, vol. 42, pp. 1651–1668, 2018.
[25] N. Saeed, A. Celik, T. Y. Al-Naffouri, and M.-S. Alouini, “Underwater
optical wireless communications, networking, and localization: A
survey,” Ad Hoc Networks, vol. 94, p. 101935, 2019.
[26] M. Catellani and L. Sabattini, “Distributed control of a limited angular
field-of-view multi-robot system in communication-denied scenarios:
A probabilistic approach,” IEEE Robotics and Automation Letters,
vol. 9, no. 1, pp. 739–746, January 2024.
[27] Z. Xun, J. Huang, Z. Li, Z. Ying, Y. Wang, C. Xu, F. Gao, and
Y. Cao, “Crepes: Cooperative relative pose estimation system,” in 2023
IEEE/RSJ International Conference on Intelligent Robots and Systems
(IROS), 2023, pp. 5274–5281.
[28] V. Walter, M. Saska, and A. Franchi, “Fast mutual relative localization
of uavs using ultraviolet led markers,” in 2018 International Confer-
ence on Unmanned Aircraft Systems (ICUAS), 2018, pp. 1217–1226.
[29] Y. Tian, K. Liu, K. Ok, L. Tran, D. Allen, N. Roy, and J. P. How,
“Search and rescue under the forest canopy using multiple uavs,” The
International Journal of Robotics Research, vol. 39, 2020.
[30] N. Fung, J. G. Rogers, C. Nieto, H. I. Christensen, S. Kemna, and G. S.
Sukhatme, “Coordinating multi-robot systems through environment
partitioning for adaptive informative sampling,” International Confer-
ence on Robotics and Automation (ICRA), pp. 3231–3237, 2019.
[31] S. Mayya, D. S. D’antonio, D. Salda˜na, and V. Kumar, “Resilient task
allocation in heterogeneous multi-robot systems,” IEEE Robotics and
Automation Letters, vol. 6, no. 2, pp. 1327–1334, 2021.
[32] A. A. Tziola and S. G. Loizou, “Autonomous task planning for hetero-
geneous multi-agent systems,” in 2023 IEEE International Conference
on Robotics and Automation (ICRA), 2023, pp. 3490–3496.
[33] L. Bramblett, S. Gao, and N. Bezzo, “Epistemic prediction and plan-
ning with implicit coordination for multi-robot teams in communica-
tion restricted environments,” in 2023 IEEE International Conference
on Robotics and Automation (ICRA), 2023, pp. 5744–5750.
[34] L. Yan, T. Stouraitis, and S. Vijayakumar, “Decentralized ability-aware
adaptive control for multi-robot collaborative manipulation,” IEEE
Robotics and Automation Letters, vol. 6, no. 2, pp. 2311–2318, 2021.
[35] N. Jadhav*, W. Wang*, D. Zhang, O. Khatib, S. Kumar, and S. Gil,
“A wireless signal-based sensing framework for robotics,” The Inter-
national Journal of Robotics Research, 2022.
[36] Y. Xianjia, L. Qingqing, J. P. Queralta, J. Heikkonen, and T. Wester-
lund, “Applications of uwb networks and positioning to autonomous
robots and industrial systems,” in 10th Mediterranean Conference on
Embedded Computing (MECO).
IEEE, Jun. 2021.
[37] A. Arun, R. S. Ayyalasomayajula, W. Hunter, and D. Bharadia,
“P2SLAM: Bearing based wifi slam for indoor robots,” IEEE Robotics
and Automation Letters, vol. PP, pp. 1–1, 2022.
[38] W. Wang, V. Cai, and S. Gil, “MULAN-WC: Multi-robot localization
uncertainty-aware active nerf with wireless coordination,” Interna-
tional Conference on Intelligent Robots and Systems (IROS), 2024.
[39] M. Cavorsi, N. Jadhav, D. Salda˜na, and S. Gil, “Adaptive malicious
robot detection in dynamic topologies,” 2022 IEEE 61st Conference
on Decision and Control (CDC), pp. 2236–2243, 2022. [Online].
Available: https://api.semanticscholar.org/CorpusID:255597504
[40] N. Jadhav*, S. Bhattacharya*, D. Vogt, Y. Aluma, P. Tonessen,
A. Prabhakara, S. Kumar, S. Gero, R. J. Wood, and S. Gil, “Reinforce-
ment learning–based framework for whale rendezvous via autonomous
sensing robots,” Science Robotics, vol. 9, no. 95, p. eadn7299, 2024.
[41] R. S. Jabari and D. J. Stilwell, “Range-based auv navigation expressed
in geodetic coordinates,” in OCEANS 2016 MTS/IEEE Monterey, 2016.
[42] J. Jimenez, A. Wolek, D. J. Stilwell, J. McMahon, and B. Dzikowicz,
“Experimental results in bearings-only tracking using the sequential
Monte-Carlo probability hypothesis density filter,” in Signal Process-
ing, Sensor/Information Fusion, and Target Recognition XXVIII, vol.
11018.
SPIE, 2019, p. 1101808.
[43] A. Fishberg, B. J. Quiter, and J. P. How, “MURP: multi-agent ultra-
wideband relative pose estimation with constrained communications
in 3d environments,” IEEE Robotics and Automation Letters, vol. 9,
no. 11, pp. 10 612–10 619, 2024.
[44] M. A. Shalaby, C. C. Cossette, J. Le Ny, and J. R. Forbes, “Multi-
robot relative pose estimation and imu preintegration using passive
uwb transceivers,” Trans. Rob., vol. 40, p. 2410–2429, Feb. 2024.
[45] W. Wang, A. Kemmeren, D. Son, J. Alonso-Mora, and S. Gil, “Wi-
Closure: reliable and efficient search of inter-robot loop closures using
wireless sensing,” IEEE International Conference on Robotics and
Automation (ICRA), pp. 2069–2075, 2022.
[46] B. Yamauchi, “Frontier-based exploration using multiple robots,” in
AGENTS ’98, 1998.
[47] J. Banfi, A. Q. Li, I. M. Rekleitis, F. Amigoni, and N. Basilico, “Strate-
gies for coordinated multirobot exploration with recurrent connectivity
constraints,” Autonomous Robots, vol. 42, pp. 875–894, 2018.
[48] B. Zhou, Y. Zhang, X. Chen, and S. Shen, “FUEL: fast uav exploration
using incremental frontier structure and hierarchical planning,” IEEE
Robotics and Automation Letters, vol. 6, pp. 779–786, 2020.
[49] O. Peltzer, A. Bouman, S.-K. Kim, R. Senanayake, J. Ott, H. Delecki,
M. Sobue, M. J. Kochenderfer, M. Schwager, J. Burdick, and A.-a.
Agha-mohammadi, “FIG-OP: exploring large-scale unknown environ-
ments on a fixed time budget,” in IEEE International Conference on
Intelligent Robots and Systems (IROS), 2022, pp. 8754–8761.
[50] R. A. Finkel and J. L. Bentley, “Quad trees: A data structure for
retrieval on composite keys,” Acta Informatica, vol. 4, pp. 1–9, 1974.
[51] N. Jadhav, W. Wang, D. Zhang, S. Kumar, and S. Gil, “Toolbox re-
lease: A wifi-based relative bearing sensor for robotics,” International
Conference on Intelligent Robots and Systems, 2022.
[52] Zephyr-dwm1001.
[53] J. Xiong and K. Jamieson, “Arraytrack: A fine-grained indoor location
system,” in Proceedings of the 10th USENIX Conference on Networked
Systems Design and Implementation, ser. nsdi’13, 2013, p. 71–84.
[54] J. H¨orner, “Map-merging for multi-robot system.” [Online]. Available:
https://github.com/hrnr/m-explore
[55] H. Umari and S. Mukhopadhyay, “Autonomous robotic exploration
based on multiple rapidly-exploring randomized trees,” in IEEE Inter-
national Conference on Intelligent Robots and Systems (IROS), 2017.
[56] S. M. LaValle, “Rapidly-exploring random trees : a new tool for path
planning,” The annual research report, 1998.
[57] G. Grisetti, C. Stachniss, and W. Burgard, “Improved techniques for
grid mapping with rao-blackwellized particle filters,” IEEE Transac-
tions on Robotics, vol. 23, no. 1, pp. 34–46, 2007.
[58] C. R¨osmann, F. Hoffmann, and T. Bertram, “Integrated online trajec-
tory planning and optimization in distinctive topologies,” Robotics and
Autonomous Systems, vol. 88, pp. 142–153, 2017.
