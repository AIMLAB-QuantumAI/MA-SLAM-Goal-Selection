## PDF page 1
Explore-Bench: Data Sets, Metrics and Evaluations for Frontier-based
and Deep-reinforcement-learning-based Autonomous Exploration
Yuanfan Xu, Jincheng Yu, Jiahao Tang, Jiantao Qiu, Jian Wang, Yuan Shen, Yu Wang and Huazhong Yang
Abstract— Autonomous exploration and mapping of un-
known terrains employing single or multiple robots is an
essential task in mobile robotics and has therefore been widely
investigated. Nevertheless, given the lack of uniﬁed data sets,
metrics, and platforms to evaluate the exploration approaches,
we develop an autonomous robot exploration benchmark en-
titled Explore-Bench. The benchmark involves various explo-
ration scenarios and presents two types of quantitative metrics
to evaluate exploration efﬁciency and multi-robot cooperation.
Explore-Bench is extremely useful as, recently, deep rein-
forcement learning (DRL) has been widely used for robot
exploration tasks and achieved promising results. However,
training DRL-based approaches requires large data sets, and
additionally, current benchmarks rely on realistic simulators
with a slow simulation speed, which is not appropriate for
training exploration strategies. Hence, to support efﬁcient DRL
training and comprehensive evaluation, the suggested Explore-
Bench designs a 3-level platform with a uniﬁed data ﬂow and
12× speed-up that includes a grid-based simulator for fast
evaluation and efﬁcient training, a realistic Gazebo simulator,
and a remotely accessible robot testbed for high-accuracy tests
in physical environments. The practicality of the proposed
benchmark is highlighted with the application of one DRL-
based and three frontier-based exploration approaches. Fur-
thermore, we analyze the performance differences and provide
some insights about the selection and design of exploration
methods. Our benchmark is available at https://github.
com/efc-robot/Explore-Bench.
I. INTRODUCTION
Autonomous exploration of unknown environments aiming
to acquire information and to build a map is a fundamental
task for mobile robotic systems that has been widely in-
vestigated in a single-robot or multi-robot setup. Traditional
exploration methods are based on frontiers that separate the
free from the unknown regions [1]–[4]. The main difference
among these strategies considers selecting the frontiers to
be visited next, with the majority of these techniques being
greedy or heuristic, e.g., cost-based [5], [6], sample-based
[7], and potential ﬁeld-based exploration [8].
While mobile robot exploration approaches have been
widely investigated, there is still a lack of a uniﬁed bench-
mark for performance evaluation. The researchers typically
challenge their newly proposed exploration strategy against
other approaches through custom-designed simulation or
experimental scenarios, with the relevant data sets usually
This work was supported by National Natural Science Foundation of
China (No. U19B2019, M-0248), Tsinghua-Meituan Joint Institute for
Digital Life, Tsinghua EE Independent Research Project, Beijing National
Research Center for Information Science and Technology (BNRist), and
Beijing Innovation Center for Future Chips.
All authors are with Department of Electronic Engineering, Ts-
inghua University, Beijing, China. xuyf20@mails.tsinghua.edu.
cn, {yu-jc,yu-wang}@tsinghua.edu.cn
being unavailable. Moreover, some speciﬁc scenarios may be
explicitly chosen in favor of their proposed approach. Hence,
the lack of uniﬁed data sets discourages the evaluation from
being reproducible and objective. Adding to the unavailable
public data sets, there is also a lack of a complete and
principled evaluation system appropriate for mobile robot
exploration approaches. Currently, the performance metric
quantifying the exploration results is usually limited to the
exploration cost or efﬁciency, as there is no metric to evaluate
the multi-robot cooperation and task allocation, which are
essential in multi-robot exploration scenarios.
Deep reinforcement learning (DRL) approaches have been
proposed to address the exploration tasks, outperforming
traditional approaches in several scenarios [9]–[11]. How-
ever, DRL-based methods require iterative interactions with
the environment to obtain training data. Current robotics
benchmarks utilize realistic-but-slow simulation platforms
such as Gazebo [12], and Player/Stage [13], which are
incapable of providing sufﬁcient training data for DRL in a
reasonable time frame. Both simulators consume enormous
computing resources, as ﬁrst they render the sensor data and
then build the corresponding map.
Given that DRL algorithms exclude the speciﬁc method
of location and mapping, we design a grid-based simulator
that directly provides the localization and mapping results for
DRL-based exploration achieving 12× speed-up compared to
Gazebo. Moreover, DRL-based exploration strategies require
diverse training data. Opposing to Gazebo, which provides
dozens of scenarios manually, the proposed grid-based sim-
ulator can automatically generate thousands of scenarios.
In addition to the fast grid-based simulator, the realistic
simulators (such as Gazebo) and the real world deployment
are mandatory for comprehensive evaluation. Therefore, we
design a 3-level platform including a fast grid-based sim-
ulator, Gazebo, and a real-world testbed. To guarantee the
consistency of the evaluation results and reduce the difﬁculty
of deployment on different levels, we employ a uniﬁed data
ﬂow and interface. Overall, we propose an autonomous ex-
ploration benchmark called Explore-Bench, providing uniﬁed
data sets, evaluation metrics and fast-to-deploy platform.
We further evaluate the traditional and DRL-based methods
on our 3-level benchmark, verify the metrics’ effectiveness
and practicality, and provide some insights regarding the
selection and design of exploration strategies.
The contributions of this paper are summarized as follows:
1) Data Sets: We design various open-source exploration
scenarios to improve the comprehensiveness and objectivity
of the evaluation system. Opposing to current benchmarks
arXiv:2202.11931v1  [cs.RO]  24 Feb 2022


## PDF page 2
that involve several ﬁxed simulation scenes, we deﬁne the
critical elements of common exploration scenarios, i.e., loop,
narrow corridor, corner, and multiple rooms, and combine
them to form rich data sets.
2) Metrics: We propose two types of metrics to evaluate
the exploration strategies’ performance from various aspects.
Speciﬁcally, efﬁciency metrics, as a form of quantitative
metrics, utilize the total exploration time and the intermediate
time when robots cover most unknown regions. Collabora-
tion metrics include the standard deviation of the independent
exploration areas and the ratio of the overlapping exploration
area by multiple robots.
3) Platform: We assist researchers to efﬁciently develop
and evaluate their DRL-based exploration algorithms by
designing a fast grid-based simulator with 12× speed-up
compared to realistic simulators. Combined with Gazebo and
the real remotely accessible testbed, our benchmark forms a
3-level platform.
4) Evaluations: We highlight the effectiveness of the pro-
posed benchmark on four representative exploration meth-
ods: cost-based frontier exploration [14], sample-based RRT-
explore [7], potential ﬁeld exploration SMMR-explore [8]
and DRL-based exploration [11], [15]. Each method is
implemented in a single-robot setup and a multi-robot one.
II. RELATED WORK
Autonomous exploration of unknown environments has
been widely investigated in mobile robotics. Traditional
methods adopt frontier-based techniques, ﬁrst proposed by
Yamauchi et al. [1]. Cost-based methods [5], [6], [16] always
navigate robots towards the nearest frontier and can be
easily extended to a multi-robot setup, where robots share
information but select the nearest frontier independently [4].
To enable efﬁcient exploration, Umari et al. [7] propose
a sample-based exploration method that employs multiple
Rapidly-exploring Random Trees (RRTs) to detect the fron-
tier. Yu et al. [8] design a potential ﬁeld exploration method
termed SMMR-Explore to eliminate the goal’s back-and-
forth changes. Deep reinforcement learning (DRL) allows
a robot to learn from its own experiences and to generate
adaptive goals for unknown environments. Niroui et al. [9]
design an Asynchronous Advantage Actor-critic (A3C) [17]
network to output the goal frontier when the map, robot’s
location, and all possible frontiers are a priori known. Zhu
et al. [10] also train an A3C policy, but the output is the next
visiting direction. Chaplot et al. [11] adopt a global policy
and predict a long-term goal for the entire unknown area.
In the context of autonomous robotic exploration, the
literature offers several performance evaluations and bench-
marking studies. For example, Amigoni et al. [18] experi-
mentally assess the strengths and weaknesses of four single-
robot exploration strategies. Couceiro et al. [19] introduce
two performance metrics and conduct several simulation
experiments to benchmark ﬁve multi-robot exploration and
mapping algorithms. Faigl et al. [20] develop an evaluation
methodology and provide a benchmark to compare frontier-
based approaches in a well-deﬁned evaluation environment.
(a)
(b)
(c)
(d)
(e)
(f)
Fig. 1: Screenshots of typical simulation scenarios in Gazebo
(a) loop: square loop, (b) narrow corridor, (c) corner: clutter
environment with many corners, (d) multiple rooms, (e) square loop
with four narrow corridors, (f) four rooms with many corners.
Yan et al. [21] present a collection of metrics to objectively
compare different algorithms that can be applied to collabo-
rative multi-robot exploration. However, none of these works
provide public data sets to evaluate exploration approaches
nor principled metrics to evaluate each method’s explo-
ration efﬁciency and multi-robot coordination capabilities.
Furthermore, the slow simulation speed of the experimental
platforms employed does not afford to develop and evaluate
DRL-based approaches.
III. DATA SETS
Our data sets contain the following typical basic scenarios
and their combinations.
A. Loop
A loop often appears in indoor scenarios as an environ-
mental structure, with Fig. 1(a) presenting a simple 20 ×
20m2 square loop. The shape of a loop can also be circular
or other. Robots are more likely to revisit areas that have
already been explored when the task involves a loop closure.
This process is known as overlapping and is a signiﬁcant
source for exploration inefﬁciency. Therefore, the scenarios
involving loops are appropriate for evaluating the stability
and sustainability of an exploration approach.
B. Narrow Corridor
Narrow corridors often appear as the junction of two re-
gions. The corridor can be winding or straight, and the width
can also be changed. For example, the scenario illustrated
in Fig. 1(b) has a 6m long narrow corridor connecting two
7×20m2 spaces. When robots come across a narrow corridor,
they must decide whether to enter it or to continue exploring
the current space. It should be noted that a robot’s ability to
pass through a corridor smoothly and quickly is essential for
autonomous exploration. This scenario is designed to chal-
lenge the ﬂexibility and safety of the exploration algorithm
under evaluation.
C. Corner
Although corners represent an environmental feature type
with limited information gain, they still must be explored
for completeness. Fig. 1(c) presents a typical scenario that is


## PDF page 3
cluttered with small corners. When a robot meets a corner, it
can make one of the following decisions. Either pursue the
short-term gain, i.e., not exploring the remaining unexplored
small corners and prioritize the exploration of large areas,
or plan for the long term, i.e., visit every corner in time
to avoid backtracking, as these missing unexplored parts
might impose a high backtracking cost. This type of scenario
can comprehensively reﬂect the balance between exploration
completeness and efﬁciency and the trade-off between an
exploration approach’s short and long-term gain.
D. Multiple Rooms
Multiple rooms are common in indoor exploration tasks,
with a typical ofﬁce-like environment considering ﬁve 6 ×
6m2 rooms presented in Fig. 1(d). A speciﬁc scenario may
vary in the number, size, and distribution of the rooms. In
this work, we design scenarios involving multiple rooms to
evaluate the overall performance of an exploration method.
E. Combination
The above basic scenarios are simple in structure and
evaluate speciﬁc key properties of the exploration algorithms.
Nevertheless, we combine these and build more complex sce-
narios to evaluate the overall performance of the exploration
approaches. Fig. 1(e)-(f) depict two combination examples:
a square loop with four narrow corridors and rooms with
many corners. It is worth noting that more combinations are
open-source on our website and welcome the contribution
from the community to enrich the data sets.
Considering Gazebo and real environment scenarios, these
must be created manually. Therefore, we design ten simula-
tion scenarios for Gazebo and ﬁve for the real testbed. Our
benchmark also aims to provide rich data sets on the grid-
based simulator for efﬁcient DRL training, and therefore we
provide thousands of scenarios generated automatically on
the proposed fast simulator. The generation details of the
latter will be introduced in Section V.
IV. METRICS
A. Efﬁciency Metrics
In current autonomous exploration studies, common per-
formance evaluation metrics are the total time required for
exploration and the distance traveled per robot at the end
of an exploration run. An exploration run terminates when
the target exploration percentage of the entire environment
is completed, e.g., 99%.
Typically, an autonomous exploration task is deﬁned as
a process where robots gradually explore unknown regions.
Therefore, the robot’s behavior during exploration is equally
important to the ﬁnal exploration results, reﬂecting the al-
gorithm’s performance from a new perspective. Hence, two
efﬁciency metrics are proposed as follows:
• The total time Ttotal when the exploration ratio is 99%.
• The time Ttopo when the exploration ratio is 90%.
In most scenarios, a 90% coverage indicates that the
robots have acquired essential topological information,
including the overall terrain structure and connectivity,
which for exploration tasks such as disaster relief and
target search are more important features than map
completeness.
Exploiting these two metrics simultaneously reﬂects the
strength and weakness of an exploration algorithm, as low
exploration efﬁciency in the early stage to model all the
details produce a small Ttotal but large Ttopo, which does
not pose an optimum solution.
B. Collaboration Metrics
Our benchmark scheme supports multi-robot systems eval-
uation, and therefore we design the corresponding robot
collaboration metrics to analyze the multi-robot exploration
performance quantitatively. The rationality and fairness of
the multi-robot exploration region allocation are evaluated
through the load balance metrics. A well-performing multi-
robot exploration approach should balance the areas explored
by different robots, enhancing the system’s efﬁciency and
robustness, and avoid uneven task distribution.
Let N robots explore and map an unknown environment,
with Si, 1 ≤i ≤N the area covered by the i-th robot
when the exploration run ends. In this work, we evaluate the
load balance of an exploration method utilizing the standard
deviation σ of the independent exploration areas:
σ =
sPN
i=1(Si −S)2
N
(1)
S =
PN
i=1 Si
N
(2)
Collaborative multi-robot exploration approaches greatly
enhance exploration efﬁciency. Thus we evaluate the col-
laboration effectiveness by calculating the ratio ro of the
overlapping area So explored by multiple robots:
ro =
So
Stotal
=
PN
i=1 Si −Stotal
Stotal
(3)
where Stotal is the total area of the terrain to be explored.
V. PLATFORM
To deploy and evaluate various exploration methods on the
proposed data sets and metrics, we develop a 3-level plat-
form involving a grid-based simulator (Level-0), a realistic
simulator Gazebo (Level-1), and a real robot testbed (Level-
2) as shown in Fig. 2(a). It is worth noting that the Level-0
simulator is especially designed for fast DRL training.
A. Data ﬂow and interface
A complete autonomous exploration system follows the
uniﬁed data ﬂow presented in Fig. 2(b). The robots initially
perceive their surroundings exploiting their onboard sensors,
localize themselves and build the corresponding map. In a
multi-robot system setup, the individually built maps are
shared among all robots and merged into a single uniﬁed
map. Then the exploration algorithm exploits the merged
map and robot pose as input and outputs the goal locations
to explore the environment further.


## PDF page 4
Motion Module
Location & Mapping
Module
Robot
Exploration Module
sensor data
odometry
velocity
command
map
pose
map
pose
goal
Algorithm
Library
User
Defined
Real Environment
Grid-based Simulator
Data Sets
DRL 
Training
Gazebo
Data Sets
Evaluation 
Metrics
Data Sets
Evaluation 
Metrics
(a) 3-level platform
(b) Unified data flow and interface
(c) The perception part on different levels
Local Map
Extraction
Level-0
State List
gt_pose
gt_map
map
pose
gt_pose
Level-0
Onboard
LIDAR
Robot
Level-1/2
environment
Laser Scan
map
①
②
①Render Data
②Mapping ALG
Level-1 & 2
pose
Evaluation 
Metrics
Fig. 2: (a) The overview of our proposed 3-level platform, including a grid-based simulator for fast DRL training, Gazebo and real
environment for evalution. (b) The uniﬁed data ﬂow and interface (adapted and concluded from previous work [7], [21]). Different
exploration strategies take uniﬁed inputs and output the exploration goal. (c) The different perception parts. Level-0 utilizes a new
approach to simplify the rendering, location and mapping and accelerates the simulation (gt is the abbreviation of ground truth).
Our benchmark scheme utilizes the Robot Operating Sys-
tem (ROS) [22] and its open-source or modiﬁed packages to
implement the uniﬁed data ﬂow and interface for the Level-
1 and Level-2 evaluation stages, containing the following
modules.
• Location Module: The ground truth pose originating
from the Gazebo parameters is employed for accu-
rate localization. Given that in real environments the
ground-truth robot pose is unknown, we utilize the
robot pose ekf [23] package to estimate its 3D pose.
• Mapping Module: We adopt Cartographer [24] to per-
form a laser-based SLAM to build a 2-D occupancy
grid map. Our platform also supports other laser-based
mapping algorithms, such as gmapping [25]. In multi-
robot scenarios, we modify the multirobot map merge
[26] package to merge the maps created from all robots
by exploiting their relative positions.
• Exploration Module: This module affords users to de-
sign their exploration algorithms and compare in our
provided algorithm library. Each exploration method
utilizes a uniﬁed 2D-map and the robots’ locations as
input and outputs a goal (coordinates of a position)
to navigate to.
Hence, the proposed 3-level platform
provides a uniﬁed interface for different exploration
methods and different levels.
• Motion Module: We adopt the move base [27] package
for the path planning and collision avoidance.
B. Fast grid-based simulator (Level-0)
Level-1 and Level-2 are sufﬁcient for evaluating traditional
exploration methods. However, the expensive data resulting
from the slow simulation speed prohibits efﬁciently training
and evaluating deep learning techniques. The perception part
in the uniﬁed data ﬂow consumes huge computing resources
and limits the simulation speed, with the most computation-
intensive operations being the Render Data and Mapping
Algorithm (Fig. 2(c)). The former acquires sensor data from
the environment and the latter converts the data into a map
and optimizes the robot pose. These two operations impose
the highest processing burden during a single processing step.
Therefore, current exploration benchmarks do not consider
DRL-based methods. To speed up the robots’ perception
during simulation, we exploit the simplicity and control-
lability of our grid-based simulator and directly extract
the local ground-truth map to quickly provide the inputs
for the exploration methods under evaluation. Concretely,
we ﬁrst intercept the unobstructed perceptible area according
to the robot’s current location and sensor range and then use
Bresenham’s line algorithm [28] to simulate the 2D LIDAR
scanning and mapping process. In the multi-robot setup, as
a grid map is stored as an array, map merging is achieved by
traversing the elements in the array and updating the status.
Considering the remaining modules:
Location Module: The grid-based simulator updates a list
with the robots’ states and poses.
Motion Module: We provide a global planner utilizing the
A* algorithm that aims to ﬁnd the optimal and collision-free
path. Then we calculate the robot’s approximate orientation
and velocity at each grid cell along the path. Compared with
Gazebo and the real robotics testbed, simulating the robot’s
actual continuous motion can be neglected in the grid-based
simulator, i.e., the robot “teleports” between the grid cells
accelerating the simulation.
C. Diverse simulation scenarios generator
Diverse training scenarios beneﬁt obtaining a robust and
efﬁcient DRL-based exploration policy. Unlike the scenarios
in Level-1/2 that are constructed manually, we present for
Level-0 two methods to create data sets automatically:
1) Relying on the Gazebo’s simulation scenario blueprints.
Once designing a scenario in Gazebo is completed, we
employ the gazebo ros 2Dmap plugin [29] to generate a 2D


## PDF page 5
TABLE I: Speed comparison on different levels
time (s)
CPU usage (%)
speed-up
Level-0
1.43
100
36x
Level-1
3.3
515
3x
Level-2
10
-
1x
occupancy map from the simulated world. The grid map from
Level-1 can be directly added to the data sets of Level-0.
2) A built-in tool for automatically generating scenarios.
A simulation scenario in the Level-0 is essentially a ternary
matrix (occupied, free and unknown cases). Setting the value
of elements in the matrix affords dividing rooms, building
narrow corridors and loops, and placing corners. According
to our combination of rules presented in Section III, we can
generate countless simulation scenarios with little effort.
VI. EXPERIMENTS AND RESULTS
A. Setup
As already mentioned, we rely on Gazebo for the Level-
1 simulator and implement the autonomous mapping and
exploration utilizing some modiﬁed ROS packages. The
simulation robot is a Turtlebot3 Burger [30] with a 360◦
laser scanner, whose distance range is 7m. The Level-0 grid-
based simulator is implemented in Python and is accelerated
through multiprocessing. All simulations and evaluations are
performed on a Desktop PC with an Intel Core I7-7920
processor and an NVIDIA 1080Ti GPU. Considering the
Level-2 testbed, we employ a real Xtark robot [31] equipped
with a laser scanner, an IMU sensor, and a wheel odometer.
B. Comparison of inference speed
Considering a single exploration task, we evaluate the sim-
ulation time and the CPU usage to illustrate the speed-up of
the proposed platform, and demonstrate its appropriateness
for fast DRL training and evaluation.
Suppose the scenario where a robot explores a straight
corridor of 10m long. The maximum translational velocity
is less than 1m/s [30], [31]. Hence, a real robot requires
at least 10s to complete this task. Gazebo can achieve a
high simulation speed-up, only accelerating the motion of
the robot. However, as processing laser scan and mapping
consume lots of computing resources, the largest speed-
up factor for Gazebo during exploration is 3× on our
desktop, raising the CPU usage to 515% and requiring 3.3s
to complete the simulation. For the same task, our Level-0
grid-based simulator requires 1.43s imposing a 100% CPU
usage and thus affords parallelizing ﬁve more environments
under the same computing resources. Hence, the training and
evaluation efﬁciency increases by 12× compared to Gazebo
and 36× to a real-world scenario as illustrated in Table I.
C. Consistency of evaluation results
We also evaluate the consistency of the experimental
results obtained from our benchmark by deploying two
exploration approaches in the ﬁve rooms scenario illustrated
in Fig. 1(d). Table II indicates that the order (ﬁeld performs
better than cost) is preserved on different levels and the
TABLE II: Consistency evaluation for different levels
Ttopo (s)
Ttotal (s)
σ (m2)
ro (%)
cost
ﬁeld
cost
ﬁeld
cost
ﬁeld
cost
ﬁeld
Level-0
134
100
172
125
0.09
0.01
0.10
0.04
Level-1
145
101
201
131
0.08
0.04
0.32
0.16
Level-2
119
84
130
93
0.08
0.01
0.21
0.16
robot travels along a similar trajectory. Hence, the evalua-
tion results remain consistent, highlighting that simulation
acceleration through our grid-based simulator is effective.
D. Evaluation
We implement four typical autonomous exploration meth-
ods on our benchmark, with each technique implemented in a
single and a multi-robot (two robots) version. The challenged
methods are:
1) Cost: This approach always selects the nearest frontier
during exploration [1]. For the multi-robot version, robots
share perceptual information but select the nearest frontier
independently [4].
2) Sample: This method detects frontiers utilizing the
rapidly-exploring randomized trees (RRT) [7]. In this work,
we extend RRT to facilitate multi-robot scenarios by growing
multiple trees independently.
3) Potential Field: This approach builds the potential ﬁeld
from the surroundings and selects the frontier with the largest
potential gradient [8]. Multi-robot cooperation is enabled by
introducing a new repulsive potential between the robots.
4) Deep Reinforcement Learning: This technique deploys a
DRL-based policy to determine the global goal [11] and then
the nearest frontier to the global goal is selected. Training
the policy for multiple robots requires exploiting the shared
information through the entire robotic network, including the
merged map and the robot’s relative pose. In this work, we
only train the policy on the Level-0 simulator and evaluate
the performance on all levels.
Table III and Table IV enumerate the quantitative statistics
of the exploration approaches in Level-1 Gazebo for a single-
robot and a multi-robot system, respectively. The data sets
for evaluation are the six exploration scenarios depicted in
Fig. 1. For simpliﬁcation, we use loop, corridor, corner,
room, comb1 & 2 to represent them. The evaluation results
in Level-0 and Level-2 are not shown in our paper due to the
consistency of our platform. Given that the robots’ start pose
affects the exploration performance, especially in the multi-
robot system, we study two extreme cases: robots being far
away from each other and being close to each other. The
parameters of all modules except exploration module keep
the same and researchers can refer to our website for details.
1) Comparison on Efﬁciency: The Ttopo and Ttotal met-
rics of Table III and Table IV reveal an exploration efﬁ-
ciency ranking from high to low as follows: Potential ﬁeld,
sample, cost and DRL. The potential ﬁeld method exploits
the global information and integrates the distance to the
frontier and the potential information gain. The sample-based
method does not utilize global information and the frontier
detection only relies on random tree generation. Although
the frontier selection depends on distance and information


## PDF page 6
TABLE III: Performance evaluation of exploration approaches in single-robot scenarios.
cost
sample
ﬁeld
DRL
Ttopo (s)
Ttotal (s)
Ttopo (s)
Ttotal (s)
Ttopo (s)
Ttotal (s)
Ttopo (s)
Ttotal (s)
loop
124
145
145
180
131
152
190
214
corridor
162
169
166
170
158
162
160
266
corner
210
426
171
331
133
324
324
381
room
159
210
176
211
156
191
270
315
comb1
169
175
141
192
165
183
249
297
comb2
230
537
249
439
224
547
588
755
TABLE IV: Performance evaluation of exploration approaches in multi-robot scenarios.
cost
sample
ﬁeld
DRL
Ttopo
(s)
Ttotal
(s)
σ
(m2)
ro
(%)
Ttopo
(s)
Ttotal
(s)
σ
(m2)
ro
(%)
Ttopo
(s)
Ttotal
(s)
σ
(m2)
ro
(%)
Ttopo
(s)
Ttotal
(s)
σ
(m2)
ro
(%)
loop
f∗
84
91
0.04
0.21
69
85
0.12
0.18
60
74
0.03
0.13
130
190
0.11
0.15
c§
111
131
0.03
0.91
80
84
0.06
0.13
68
73
0.05
0.15
94
105
0.08
0.15
corridor
f
51
74
0.02
0.06
66
88
0.01
0.01
50
54
0.01
0.01
152
167
0.03
0.31
c
124
130
0.08
0.46
121
126
0.01
0.70
102
106
0.06
0.43
166
230
0.27
0.46
corner
f
168
185
0.07
0.72
173
233
0.36
0.23
157
172
0.01
0.13
406
496
0.27
0.39
c
174
185
0.13
0.54
101
132
0.03
0.21
129
152
0.11
0.67
188
266
0.09
0.26
room
f
145
201
0.08
0.32
113
138
0.13
0.32
101
131
0.04
0.16
249
407
0.09
0.16
c
200
240
0.10
0.20
125
135
0.18
0.22
108
194
0.10
0.33
252
428
0.08
0.34
comb1
f
156
167
0.03
0.58
202
213
0.02
0.03
94
116
0.02
0.01
277
281
0.04
0.47
c
246
260
0.10
0.64
118
122
0.10
0.23
110
116
0.02
0.27
245
282
0.09
0.26
comb2
f
120
320
0.07
0.54
189
427
0.24
0.36
151
248
0.09
0.49
291
617
0.17
0.22
c
146
168
0.05
0.19
144
260
0.03
0.34
154
189
0.08
0.54
270
346
0.18
0.29
∗Robots are far away from each other. §Robots are close to each other.
gain, the optimal frontier may not be detected. Therefore, the
performance of the sample-based approach is inferior to the
potential ﬁeld approach. The cost-based method detects all
possible frontiers but the selection solely relies on distance.
Finally, DRL performs worst, as we only train a high-level
planner. Without training the corresponding frontier detector
and local planner, robots often misinterpret the high-level
decisions leading to a repeated back-and-forth exploration
motion.
Our results reveal that both Ttopo and Ttotal can give
signiﬁcant insights. The case where Ttopo is much smaller
than Ttotal occurs in scenarios involving many independent
small regions, i.e., multiple rooms and corners, because
robots miss some small areas inevitably during exploration
and backtracking consumes much time. If users wish to
obtain the overall terrain structure as soon as possible without
mapping the details, an exploration algorithm with a smaller
Ttopo should be chosen.
In summary, the following guidelines are helpful when
designing an efﬁcient exploration algorithm. First, utilize
global information as much as possible. Then design a global
planner for frontier selection and an appropriate local planner
to respond to the high-level decision. Finally, deﬁne a good
trade-off between travel cost and potential information gain.
2) Comparison on Cooperation: To evaluate the coop-
erative performance of multi-robot exploration approaches,
we focus on σ and ro presented in Table IV. We observe
that the potential ﬁeld and DRL-based methods achieve
better collaboration results, affording a balanced travel load
and a smaller overlapping area. This is due to the special
design of these two methods enhancing multi-robot coop-
eration, i.e., when two robots move close to each other,
the repulsive force drives them to separate. Since we train
the policy for multi-robot exploration by employing the
Multi-Agent Reinforcement Learning (MARL) scheme, the
neural network can extract useful features from the shared
information and make high-level decisions to assign robots
to different regions. Although the overall efﬁciency is still
not high for the DRL-based approach, the cooperation is
effective. In comparison, the cost and sample-based methods
achieve good cooperation only in speciﬁc scenarios, as these
algorithms do not explicitly involve a coordination policy.
Therefore, the core guideline for designing a cooperative
multi-robot exploration approach is to effectively utilize the
shared information between robots, such as the merged map
and relative pose, through heuristic rules or properly trained
neural networks.
VII. CONCLUSION & FUTURE WORK
In this paper, we propose an autonomous exploration
benchmark called Explore-Bench. To comprehensively evalu-
ate frontier-based and deep-reinforcement-learning-based au-
tonomous exploration approaches, Explore-Bench provides
1) diverse data sets, 2) efﬁciency and collaboration metrics,
and 3) a 12× speed-up grid-based simulator to quickly
train and evaluate exploration strategies. With the applica-
tion of one DRL-based and three frontier-based exploration
approaches on the benchmark, we show that the potential
ﬁeld-based method achieves the best all-around performance
and the DRL-based method needs a more elaborate design
to outperform traditional methods. We also ﬁnd that the
trade-off between travel cost and potential information gain
affects exploration efﬁciency signiﬁcantly, and the proper
use of shared information between robots results in good
cooperation during exploration.
As future work, we would like to design additional varied
exploration scenarios, including ﬁeld and subterranean envi-
ronments, to enrich our data sets and evaluate more DRL-
based exploration approaches on our benchmark.


## PDF page 7
REFERENCES
[1] B. Yamauchi, “A frontier-based approach for autonomous exploration,”
in Proceedings 1997 IEEE International Symposium on Computational
Intelligence in Robotics and Automation CIRA’97.’Towards New Com-
putational Principles for Robotics and Automation’.
IEEE, 1997, pp.
146–151.
[2] B. Yamauchi, A. Schultz, and W. Adams, “Mobile robot exploration
and map-building with continuous localization,” in Proceedings. 1998
IEEE International Conference on Robotics and Automation (Cat. No.
98CH36146), vol. 4.
IEEE, 1998, pp. 3715–3720.
[3] W. Burgard, M. Moors, C. Stachniss, and F. E. Schneider, “Coordi-
nated multi-robot exploration,” IEEE Transactions on robotics, vol. 21,
no. 3, pp. 376–386, 2005.
[4] B. Yamauchi, “Frontier-based exploration using multiple robots,” in
Proceedings of the second international conference on Autonomous
agents, 1998, pp. 47–53.
[5] Y. Mei, Y.-H. Lu, C. G. Lee, and Y. C. Hu, “Energy-efﬁcient
mobile robot exploration,” in Proceedings 2006 IEEE International
Conference on Robotics and Automation, 2006. ICRA 2006.
IEEE,
2006, pp. 505–511.
[6] S. Oßwald, M. Bennewitz, W. Burgard, and C. Stachniss, “Speeding-
up robot exploration by exploiting background information,” IEEE
Robotics and Automation Letters, vol. 1, no. 2, pp. 716–723, 2016.
[7] H. Umari and S. Mukhopadhyay, “Autonomous robotic exploration
based on multiple rapidly-exploring randomized trees,” in 2017
IEEE/RSJ International Conference on Intelligent Robots and Systems
(IROS), 2017, pp. 1396–1402.
[8] J. Yu, J. Tong, Y. Xu, Z. Xu, H. Dong, T. Yang, and Y. Wang,
“Smmr-explore: Submap-based multi-robot exploration system with
multi-robot multi-target potential ﬁeld exploration method,” in 2021
IEEE International Conference on Robotics and Automation (ICRA),
2021.
[9] F. Niroui, K. Zhang, Z. Kashino, and G. Nejat, “Deep reinforcement
learning robot for search and rescue applications: Exploration in
unknown cluttered environments,” IEEE Robotics and Automation
Letters, vol. 4, no. 2, pp. 610–617, 2019.
[10] D. Zhu, T. Li, D. Ho, C. Wang, and M. Q.-H. Meng, “Deep
reinforcement learning supervised autonomous exploration in ofﬁce
environments,” in 2018 IEEE International Conference on Robotics
and Automation (ICRA), 2018, pp. 7548–7555.
[11] D. S. Chaplot, D. Gandhi, S. Gupta, A. Gupta, and R. Salakhutdinov,
“Learning to explore using active neural slam,” in International
Conference on Learning Representations, 2020. [Online]. Available:
https://openreview.net/forum?id=HklXn1BKDH
[12] N. Koenig and A. Howard, “Design and use paradigms for gazebo, an
open-source multi-robot simulator,” in 2004 IEEE/RSJ International
Conference on Intelligent Robots and Systems (IROS)(IEEE Cat. No.
04CH37566), vol. 3.
IEEE, 2004, pp. 2149–2154.
[13] B. Gerkey, R. T. Vaughan, A. Howard, et al., “The player/stage project:
Tools for multi-robot and distributed sensor systems,” in Proceedings
of the 11th international conference on advanced robotics, vol. 1.
Citeseer, 2003, pp. 317–323.
[14] N. Basilico and F. Amigoni, “Exploration strategies based on multi-
criteria decision making for searching environments in rescue opera-
tions,” Autonomous Robots, vol. 31, no. 4, pp. 401–417, 2011.
[15] C. Yu, A. Velu, E. Vinitsky, Y. Wang, A. Bayen, and Y. Wu, “The
surprising effectiveness of mappo in cooperative, multi-agent games,”
arXiv preprint arXiv:2103.01955, 2021.
[16] S. Wirth and J. Pellenz, “Exploration transform: A stable exploring
algorithm for robots in rescue environments,” in 2007 IEEE Interna-
tional Workshop on Safety, Security and Rescue Robotics.
IEEE,
2007, pp. 1–5.
[17] V. Mnih, A. P. Badia, M. Mirza, A. Graves, T. Lillicrap, T. Harley,
D. Silver, and K. Kavukcuoglu, “Asynchronous methods for deep rein-
forcement learning,” in International conference on machine learning.
PMLR, 2016, pp. 1928–1937.
[18] F. Amigoni, “Experimental evaluation of some exploration strate-
gies for mobile robots,” in 2008 IEEE International Conference on
Robotics and Automation.
IEEE, 2008, pp. 2818–2823.
[19] M. S. Couceiro, P. A. Vargas, R. P. Rocha, and N. M. Ferreira,
“Benchmark of swarm robotics distributed techniques in a search task,”
Robotics and Autonomous Systems, vol. 62, no. 2, pp. 200–213, 2014.
[20] J. Faigl and M. Kulich, “On benchmarking of frontier-based multi-
robot exploration strategies,” in 2015 european conference on mobile
robots (ECMR).
IEEE, 2015, pp. 1–8.
[21] Z. Yan, L. Fabresse, J. Laval, and N. Bouraqadi, “Metrics for perfor-
mance benchmarking of multi-robot exploration,” in 2015 IEEE/RSJ
International Conference on Intelligent Robots and Systems (IROS).
IEEE, 2015, pp. 3407–3414.
[22] M. Quigley, K. Conley, B. Gerkey, J. Faust, T. Foote, J. Leibs,
R. Wheeler, A. Y. Ng, et al., “Ros: an open-source robot operating
system,” in ICRA workshop on open source software, vol. 3, no. 3.2.
Kobe, Japan, 2009, p. 5.
[23] “robot pose ekf,” 2012. [Online]. Available: http://wiki.ros.org/robot
pose ekf/
[24] “cartographer,”
2016.
[Online].
Available:
http://wiki.ros.org/
cartographer
[25] “gmapping,” 2019. [Online]. Available: http://wiki.ros.org/gmapping/
[26] “multirobot map merge,” 2017. [Online]. Available: http://wiki.ros.
org/multirobot map merge/
[27] “move base,” 2020. [Online]. Available: http://wiki.ros.org/move base/
[28] J. E. Bresenham, “Algorithm for computer control of a digital plotter,”
IBM Systems journal, vol. 4, no. 1, pp. 25–30, 1965.
[29] “gazebo ros 2dmap plugin,” 2020. [Online]. Available: https://github.
com/marinaKollmitz/gazebo ros 2Dmap plugin
[30] “Turtlebot3,” 2017. [Online]. Available: https://www.turtlebot.com/
[31] “Xtark,” 2020. [Online]. Available: https://www.xtark.cn/
