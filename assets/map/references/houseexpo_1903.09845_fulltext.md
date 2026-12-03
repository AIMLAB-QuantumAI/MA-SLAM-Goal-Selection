## PDF page 1
HouseExpo: A Large-scale 2D Indoor Layout Dataset for
Learning-based Algorithms on Mobile Robots
Tingguang Li, Danny Ho, Chenming Li, Delong Zhu, Chaoqun Wang, Max Q.-H. Meng*, Fellow, IEEE
Abstract— As one of the most promising areas, mobile robots
draw much attention these years. Current work in this ﬁeld
is often evaluated in a few manually designed scenarios, due
to the lack of a common experimental platform. Meanwhile,
with the recent development of deep learning techniques, some
researchers attempt to apply learning-based methods to mobile
robot tasks, which requires a substantial amount of data. To sat-
isfy the underlying demand, in this paper we build HouseExpo,
a large-scale indoor layout dataset containing 35, 126 2D ﬂoor
plans including 252, 550 rooms in total. Together we develop
PseudoSLAM, a lightweight and efﬁcient simulation platform
to accelerate the data generation procedure, thereby speeding
up the training process. In our experiments, we build models
to tackle obstacle avoidance and autonomous exploration from
a learning perspective in simulation as well as real-world
experiments to verify the effectiveness of our simulator and
dataset. All the data and codes are available online and we
hope HouseExpo and PseudoSLAM can feed the need for data
and beneﬁt the whole community.
I. INTRODUCTION
With the signiﬁcant achievements in the AI ﬁeld [1], the
investigation of learning-based methods in the robotics area
has received more and more attention in recent years.Many
algorithms have been developed for mobile robots ranging
from autonomous exploration [2][3] to mapless navigation
[4][5].
From these achievements, the authors see the huge poten-
tial in applying learning-based methods to mobile navigation
problems. However, for the learning-based methods, the issue
of data requirement must be addressed ﬁrst. The size and
diversity of training data are crucial for the performance and
will inﬂuence the generalization ability of the methods. Since
the problems in robotics involve interactions with environ-
ments, getting data from real-world situations is impractical
considering the resource and time cost. Therefore there is a
need for a large-scale dataset and a high-performance simu-
lator to speed up the training process. On the other hand, it is
still challenging for current datasets and simulators to meet
such demand. For the existing datasets of 2D environments,
the size, as well as the variability, is limited [6][7][8], which
*The corresponding author.
Tingguang Li, Danny Ho, Chenming Li, Delong Zhu, and Chaoqun Wang
are with the Department of Electronic Engineering, The Chinese University
of Hong Kong, Shatin, N.T., Hong Kong SAR, China. Email: {tgli,
dho, dlzhu, cmli, cqwang}@ee.cuhk.edu.hk.
Max
Q.-H. Meng is with the Department of Electronic and Electrical Engineering
of the Southern University of Science and Technology in Shenzhen, China,
on leave from the Department of Electronic Engineering, The Chinese
University of Hong Kong, Hong Kong, and also with the Shenzhen
Research Institute of the Chinese University of Hong Kong in Shenzhen,
China. Email: max.meng@ieee.org.
Fig. 1.
Some house samples from HouseExpo dataset. Black pixels mean
obstacles and white pixels represent free space.
will adversely affect the algorithm’s performance. As for the
simulators, the processing time to build the map through
Simultaneous Localization And Mapping (SLAM) is time-
costing, which is a bottleneck in training the neuron networks
which routinely involve millions of trial-and-error episodes.
These issues motivate the authors to develop a large-scale
dataset, HouseExpo, and a fast simulation platform, Pseu-
doSLAM, to improve the training efﬁciency.
HouseExpo1 is a large-scale 2D ﬂoor plan dataset built on
SUNCG dataset [9], consisting of 35, 126 human-designed
2D house blueprints including 252, 550 rooms in total, rang-
ing from single-room studios to multi-room houses (some
map samples are displayed in Fig. 1). The details of the
dataset generation pipeline are presented in Section II.
PseudoSLAM is a lightweight simulation platform with
OpenAI Gym-compatible interface [10] which simulates
SLAM and the navigation process in an unknown 2D en-
vironment. It reads the data from HouseExpo, creates the
corresponding 2D environment and generates the mobile
robot to carry on different tasks in this environment. The
detailed introduction is given in Section III.
To demonstrate the effectiveness and the efﬁciency of
HouseExpo and PsdudoSLAM, we re-examine two tasks:
object avoidance and autonomous exploration, based on
Deep Reinforcement Learning (DRL) in the experiment part.
We also implement a real-world experiment on a TurtleBot.
The result shows that the knowledge learned in PseudoSLAM
can be transferred to the real world without additional ﬁne-
tuning and the indoor spatial structure can help guide the
exploration process.
In summary, our work has the following contributions:
• A large-scale 2D indoor layout dataset with a diverse
spatial structure is built, containing 35, 126 maps.
1The HouseExpo dataset and the simulation platform code are available
at https://github.com/TeaganLi/HouseExpo/
arXiv:1903.09845v4  [cs.RO]  30 Jul 2020


## PDF page 2
• A high-speed simulation platform is developed to im-
prove the training efﬁciency of DRL network.
• The effectiveness of HouseExpo and PseudoSLAM is
veriﬁed via simulation and real-world experiments.
II. HOUSEEXPO DATASET
In recent years, many researchers attempt to apply deep
learning techniques to mobile robots. However, one of the
challenges of training deep neural networks is the lack of
large datasets with diverse samples. On the one hand, the
sizes of the existing 2D ﬂoor plan datasets are limited. As
far as we know, the largest 2D ﬂoor plan datasets are MIT
campus dataset [11] and KTH campus dataset [8] with the
size of 775 and 165 ﬂoor plans, respectively. Apart from
their limited size, the lack of diversity of their samples is
another concern. Both MIT and KTH datasets are collected
from campus buildings and thus the location of rooms obeys
some particular pattern, e.g. rooms in campus buildings are
often orderly arranged along corridors. This pattern may
not apply to other scenarios like household environments,
and limits their variety of samples. Besides, neither of these
two datasets considers the importance of the connectivity
between rooms. Many rooms are isolated and a robot may
be initialized at these isolated rooms and trapped there rather
than exploring the whole environment. Furthermore, neither
of them provides easy-to-use tools to load the ﬂoor plans
into simulators, making it difﬁcult to use them for other
applications.
Due to the lack of a simple yet diversiﬁed ﬂoor plan
dataset, current work is evaluated either in simple simulated
environments [12][13], lacking realism in terms of spatial
structure, or in a limited number of similar scenes [5],
deﬁcient in verifying generalization capacity. In view of
this, we create HouseExpo dataset consisting of 35, 126
environments with a total of 252, 550 rooms to beneﬁt the
investigation of data-driven approaches.
A. Dataset Generation
The computer vision community witnessed a prosperity
in 3D indoor datasets, e.g. SUNCG dataset [9], Matter-
port3D [14] and Gibson [15] dataset, that are mainly de-
signed for vision-related tasks. We build our HouseExpo
dataset on SUNCG. The SUNCG dataset, consisting of
45, 622 manually-designed 3D house models, is originally
created to facilitate semantic scene completion, a task for
simultaneously producing a 3D voxel representation and
semantic labels by using a single-view observation. The
various human-designed house models in SUNCG make it
suitable as a base for our application.
However, there are several issues if we directly utilize the
SUNCG dataset. First of all, similar to KTH and MIT dataset,
the SUNCG dataset does not guarantee the connectivity
among rooms. In addition, some mobile robot tasks can be
treated as 2D problems [2][4][16]. Using 3D environments
in SUNCG for 2D task algorithms is inefﬁcient or even in-
applicable. Furthermore, as the SUNCG dataset is originally
designed for scene completion task, it involves too much
Fig. 2.
The pipeline of generating HouseExpo. (a) A 3D model si from
SUNCG dataset. (b) The ground cross section Pg. (c) The door cross section
Pd. (d) Find the boundary of Pg and ﬁll the outside as obstacles (denoted
as Pg′). (e) The location information of doors L is obtained via subtracting
Pd from Pg. (f) Remove the doors in Pg′ based on L. (g) Final result after
cell-ﬁlling, connectivity-checking, line reﬁnement and image cropping.
semantic information like textures, which incurs additional
computational costs.
To satisfy the demand for a large-scale 2D layout dataset,
we built HouseExpo dataset. An illustrative example of our
pipeline to generate the dataset is shown in Fig. 2. First, we
extract a 3D structure model si from SUNCG dataset. Note
that the projection of the top view of si onto a 2D plane
cannot be regarded as the desired indoor map since it fails
in reﬂecting the connectivity relationship between rooms due
to the existence of the lintel. Then we obtain the ground
cross-section plane Pg and the door cross-section plane Pd
at the height of hg and hd, respectively. As a result, the
door location set L can be easily determined by subtracting
Pd from Pg. In addition, considering that the rooms in Pg
are closed we can readily calculate the contour of the house
according to [17] and get the indoor layout Pg′ by ﬁlling in
the outside of the boundary as obstacles. Further, the doors
are removed from Pg′ with the knowledge of door location


## PDF page 3
Algorithm 1 2D Floor Plan Dataset Generation
Input: Number of SUNCG models k, ground plane height
hg, door plane height hd, number of cell-checking sam-
ples n, number of connectivity-checking samples m, area
threshold δa;
Output: The set of 2D ﬂoor plans M;
1: M = {}, i = 0, j = 0;
2: for i = 1 to k do
3:
extract a 3D model si from SUNCG;
4:
Pg = si(z = hg), Pd = si(z = hd);
5:
L = {u ∈R2 : Pg(u)̸ = Pd(u)}, u is (x, y)
coordinate;
6:
calculate the contour of Pg, ﬁll in its outside as
obstacles and get Pg′;
7:
Pg′(u) = free, for all u in L;
8:
calculate all the contours C of Pg′;
9:
ﬁll in C if area(C)< δa, for all C in C;
10:
{u1, ..., um} =UniformRandom(E, m), where E =
{u ∈R2 : Pg′(u) = free};
11:
Mij=dist(ui, uj) for all i, j ∈{0...m};
12:
repeat
13:
pick ui, uj that Mij = min(M);
14:
repeat
15:
plan a path ξ between ui and uj;
16:
if ξ = ∅then
17:
remove a cross segment between the wall and
the line(ui,uj);
18:
end if
19:
until ξ̸ = ∅
20:
until all point pairs are checked
21:
reﬁne the wall and crop the generated map Pg′;
22:
M = M ∪{Pg′};
23: end for
24: compute the similarity of M and remove duplicate ele-
ments;
25: return M
set L.
Notice that the cross section of 3D models may contain
some closed cells, caused by cross sectioning particular
regions like chimneys and unused space between rooms,
which are meaningless and must be removed. To remove
such cells, we calculate all the room contours using [17]
and then ﬁll in the small cells as obstacles. Furthermore,
to tackle the connectivity issue, we recheck the connectivity
in every generated map: (1) ﬁrst we uniformly sample m
points on Pg′ and compute the Euclidean distance of each
point pairs, denoted by the distance matrix M; (2) then we
pick the two points u and v with the shortest distance in M
and plan a path between them using A* algorithm [18]; (3)
if step (2) fails, indicating the two areas are not connected
yet and manually establishing the connectivity is necessary,
we will remove a wall segment which intersects with the line
between u and v; (4) repeat step (2) until all point pairs are
checked.
One remaining step is to reﬁne the wall appearance to
Fig. 3.
Room number distribution and room category label distribution.
maintain the consistent thickness along the same wall and
crop the image to center the house. Incidentally, there exist
some duplicate samples in our generated dataset due to the
characteristic of SUNCG, where each scene is a combination
of house models and various objects. To reduce such redun-
dancy, we re-examine the similarity among maps by simply
calculating their pixel difference and remove the duplicate
ones. The detailed introduction is given in Algorithm 1,
where k = 45622, hg = 0.01m, hd = 0.2m, n = 500,
m = 100 and δa = 2m2.
The above ﬂoor plan generation process is dataset-agnostic
and can be applied to any 3D house models. While due
to the diversity of SUNCG, human labeling is involved for
some extreme cases: (1) for some isolated rooms far from
main areas like garages, they are regarded as inaccessible
and erased from the map; (2) for some scenes where there
are no layout but only objects, we exclude them from our
HouseExpo dataset; (3) for some open/semi-open houses
where there is no wall as their boundaries, we design walls
for them to make sure every house has a distinct boundary;
(4) for some houses with unreasonable layout, for example,
the walls are shaped as some characters, we remove them
from our dataset.
B. The Statistics Information
Instead of storing ﬂoors plans as images, we store them as
JSON ﬁles where the structure information is represented as
line segments with respect to the house’s centroid coordinates
in meter, aiming to make HouseExpo more realistic. There
are 35, 126 houses with 252, 550 rooms, with a mean of 7.14
and a median of 7.0 rooms per house. Furthermore, the room
category labels are inherited from SUNCG dataset, aiming
to provide semantic information. The distribution of rooms
per house and room category labels are displayed in Fig. 3.
III. PSEUDOSLAM SIMULATION PLATFORM
A. Motivation
For learning-based algorithms on mobile robots, the typ-
ical observations are sensory data, e.g. RGB image [5] or
LiDAR scan [4]. However, due to the gap between simulation
and reality, models trained in simulators often require ﬁne-
tuning in the real world. This inspires us to utilize occupancy
grid map as observation. The occupancy grid map is an
output form of the SLAM process and it is uniform in both


## PDF page 4
TABLE I
SOME PARAMETERS IN PSEUDOSLAM THAT USERS CAN SPECIFY
Parameters
Robot conﬁguration
Robot size, step length (linear and angular)
Mode
Exploration in unknown environments or
navigation in fully known environments
Obstacle
User deﬁned or randomly generated
Resolution
Ration between meter and pixel
Sensor
Range, ﬁeld of view, noise
Noise
Linear and angular registration error
simulation and reality. Therefore, the discrepancy problem
between simulators and the real-world can be avoided.
SLAM algorithms build occupancy grid maps. However,
the computational complexity of SLAM algorithms makes
them extremely inefﬁcient for learning-based methods which
usually require a substantial amount of data at the training
stage. In light of this, we develop PseudoSLAM to simu-
late the SLAM process. Instead of using sensory data, it
directly utilizes the ground truth map to generate the map.
Consequently, it can achieve a competitive mapping result as
SLAM but at a much lower time cost.
B. Simulator Overview
PseudoSLAM abstracts away low-level sensor data pro-
cessing so that users can focus on performing high-level
strategic policy based on the built map. When developing
the simulation platform, we have two objectives: (1) Time
efﬁciency and low computational cost; (2) Close to real-
world situations such that the model developed using the
simulator can be transferred to the real world. Apart from
simulating the SLAM process, the simulation platform is
capable to generate obstacles, aiming to increase the vari-
ance of training samples and narrow its gap with the real-
life scenarios. Besides, PseudoSLAM provides an OpenAI-
Gym compatible interface so that users can easily integrate
existing learning-based methods. Furthermore, our simulator
provides some parameters that users can specify (as listed
in Table I), aiming to satisfy the need for a wider range of
applications.
C. PseudoSLAM Pipeline
The PseudoSLAM aims to simulate SLAM algorithms
with the knowledge of the ground truth of the map. Its map
format is consistent with that of the SLAM algorithms in
ROS gMapping [19] and hector slam package [20]. It is an
occupancy grid map, consisting of three states, i.e. free space,
obstacle and uncertain areas, represented by different pixel
values.
The workﬂow of PseudoSLAM is shown in Fig. 4: (1) A
ﬂoor plan is loaded as the ground truth map G; (2) The robot
pose xt is updated according to its motion, and a sector St
centered at xt with a radius of the laser range and angle of
the ﬁeld of view is cropped; (3) Process St to hide the areas
behind obstacles. The obstacle locations in the sector are
identiﬁed ﬁrst. Along the robot-obstacle line, pixels behind
the obstacle are set uncertain, and pixels between the robot
and obstacle are set free. The processed sector is denoted as
Fig. 4.
The pipeline of PseudoSLAM. (a) The ground truth map G. (b)
The cropped sector St centered at the robot xt at time t. (c) The processed
sector S′t. (d) The occupancy map Mt−1 at time t−1. (e) The occupancy
map Mt at time t.
S′t; (4) Merge S′t into the occupancy map Mt−1 built at
t −1 and obtain Mt. The whole process is repeated when
the robot is exploring an environment.
D. Noise and Uncertainty Model
Using the above pipeline, an ideal SLAM result will
be generated. However, real environments are full of noise
and uncertainty. Therefore, we explicitly add noise and
uncertainty to the simulator to minimize such gap. Here,
we simulate the noise of laser range measurement and the
laser point matching and registration uncertainty [21][22].
Besides, we assume that the total reﬂection of the laser pulse
does not exist.
1) Laser Scan Noise: There always exists noise in the
measured phase, and the laser noise is proposed to be mod-
eled as the Gaussian distribution in the literature [21][22]. To
simulate the noise, each obstacle point is shifted by x pixel
along the robot-obstacle segment, where x is sampled from
the Gaussian distribution with a mean of 0 and a user-deﬁned
standard deviation.
2) Matching & Registration Uncertainty:
As for the
SLAM, there may be matching error when registering laser
points to the global map, causing a shift of the observation
sector in the map. To simulate this phenomenon, the pro-
cessed sector is rotated by θ and transformed by a linear


## PDF page 5
Fig. 5.
Process Time Comparison. The PseudoSLAM simulator and
gMapping are tested on a laptop with Intel Core i5-6500.
shift of (x, y) in each step, while θ and (x, y) is sampled
from the Gaussian distribution with a mean of 0 and a user-
deﬁned standard deviation.
E. Obstacle Generation
As mentioned in Section III-B, adding obstacles in the
simulator can help to increase the variance of training data,
i.e. improving the diversity of ﬂoor plans. On the other hand,
most houses in the real world are ﬁlled with furniture, and
adding obstacles in our simulator can help make the model
more adaptable to real world environments.
The obstacles can be either speciﬁed by users or randomly
generated by the simulator. Users can explicitly specify the
number of obstacles, obstacle shapes and locations. The
obstacles can also be generated at random locations by the
simulator, without overlapping with themselves or with the
walls. Apart from static objects, users can also add dynamic
obstacles by providing their trajectories. This is useful for
simulating environments populated with moving people.
F. Comparison
1) Time efﬁciency: We test the time efﬁciency by compar-
ing the map building processing time using gMapping [19],
and PseudoSLAM (as shown in Fig. 5). It can be seen that
the process time of the developed simulator is much shorter
and the increment of map size does not affect the mapping
speed.
2) Map Similarity: To test how close is our simulation re-
sult to the map generated by SLAM algorithms, we evaluate
their similarity. One ﬂoor plan is picked from HouseExpo
and used to build the occupancy map using gMapping [19]
in Stage [23] and PseudoSLAM, respectively, as shown in
Fig. 6. The left top map is the result of gMapping and the
left bottom map is the result of PseudoSLAM. The right
map is the overlapped result where mismatched areas are
highlighted in red color. To compare their similarity, we
compute their Intersection over Union (IoU) where the walls
are regarded as the bounding box in terms of indoor spaces.
Our simulator achieves 98.2% of IoU, indicating the result
of our simulator is competitive to the output of SLAM
algorithms used in the real world.
Fig. 6.
Map similarity comparison. Left top map, denoted as M1 is built
by gMapping in Stage and left bottom map denoted as M2 is the output
by our simulator. Right map is the overlapped result where walls from M1
are in black color and walls from M2 are in white color. The mismatched
areas are marked in red color.
IV. EXPERIMENTS
A. Experiment Setup
In this section, we report experimental results regarding
the following questions: (i) How well does the policy trained
in PseudoSLAM generalize to real-world situations? And (ii)
whether the spatial structure information in HouseExpo can
be helpful in accelerating the exploration process?
We implement two tasks, i.e. obstacle avoidance and
autonomous exploration, to answer above questions. For the
obstacle avoidance, we train a model in our simulator, then
transfer the learned policy to a TurtleBot robot platform with-
out additional ﬁne-tuning. The robot can navigate without
collision in the room full of obstacles, showing the knowl-
edge acquired from PseudoSLAM can be generalized to
reality with zero reﬁnement. For the autonomous exploration,
we train DRL policies with ﬂoor plans from HouseExpo and
test them in new environments. The result shows the space
information can speed up the exploration process.
Both problems are formulated as Markov decision-making
process, where at time t, the agent observes a state st,
based on which it makes an action at, and receives a reward
rt accordingly. In our model, st is l × l m2 rectangular
area centered at the robot’s position and its orientation is
the same as robot’s orientation, and {at} corresponds to
three directional movements {forward, left rotation, right
rotation}. The agent is equipped with a laser with a range
of ll meters and a horizontal ﬁeld of view la degrees.
B. Obstacle Avoidance
In this part, we train a model in PseudoSLAM aiming to
navigate the robot without collision through obstacle-ﬁlled
environments and test the learned policy on a TurtleBot in the
real world. The real-world experiments are conducted in ﬁve
scenes and results show that the knowledge learned in our
simulator can be directly transferred to real robots without
any ﬁne-tuning, verifying the capability of our simulator.
In our experiment, the goal of obstacle avoidance is to
prevent the agent from hitting objects or walls, meanwhile


## PDF page 6
Fig. 7.
The learning curve of learning-based obstacle avoidance at training
stage.
TABLE II
ACTION COMMANDS USED IN SIMULATION AND REALITY. ∆x, ∆θ, v,
ω REPRESENT LINEAR STEP LENGTH (METER), ANGULAR STEP
LENGTH (DEGREE), LINEAR VELOCITY (METER/SEC) AND ANGULAR
VELOCITY (DEGREE/SEC).
forward
left rotation
right rotation
train (∆x, ∆θ)
(0.3, 0)
(0,10)
(0, -10)
test (v, ω)
(0.2, 0)
(0, 40)
(0, -40)
cover as a long distance as possible. Therefore, the reward
function rt is deﬁned as
rt =
(
−1.0,
if a collision happens at t,
αsrs + αara,
if no collision happens at t.
If collision happens at time t, the agent receives a penalty
of −1.0. Otherwise, the reward is the weighted sum of state
reward rs and action reward ra. The state reward rs is the
newly discovered area at time t, encouraging the agent to
move towards unknown areas. The action reward is deﬁned
as ra = 1forward(a), where 1 is an indicator function with
a value of 1 if at is forward and 0 otherwise, preventing the
cases where the agent keeps rotating in place. In our case,
αs = 0.9 and αa = 0.1.
The focus of our obstacle avoidance model is on recog-
nizing and avoiding obstacles, instead of reasoning about the
topology of the environment. Therefore, we train our agent in
one empty rectangular room instead of HouseExpo dataset.
At the beginning of each episode, our simulator randomly
generates n objects inside the room where n ∼U(1, 5) and
each episode lasts 200 steps. The laser range ll is 5 m and the
state length l is 3 m. The neuron network has 3 convolutional
layers as the conﬁguration in [24], followed by a Long-
Short Term Memory (LSTM) with 128 units. Proximal Policy
Optimization (PPO) [25] is employed to train the network
and the learning curve is depicted in Fig. 7.
Then we deploy the learned policy to a TurtleBot. The
gMapping algorithm is employed to construct the grid map,
with the conﬁguration consistent with that in the simulator
including observation size, laser range, map resolution, etc.
Furthermore, the actions in PseudoSLAM are discrete, so we
Fig. 8.
One test scene example. The room is 3.2 × 5.5m2 and ﬁlled with
objects.
TABLE III
OBSTACLE AVOIDANCE PERFORMANCE IN REAL-WORLD
EXPERIMENTS. #COLLISIONS IS THE TOTAL COLLISIONS HAPPENED IN
ONE SCENE OVER 10 EPISODES.
Scene 1
Scene 2
Scene 3
Scene 4
Scene 5
#Objects
6
6
7
9
9
#Collisions
2
0
2
0
2
Mean(Traj. Len.)
18.41
17.98
18.08
15.62
14.67
Var(Traj. Len.)
0.70
4.31
2.01
21.78
15.25
map the action commands to continuous space as displayed
in TABLE II. The codes run on a laptop with Intel Core i-5-
8300H and Nvidia Geforce 1050Ti, achieving a 10Hz control
rate. We evaluate our trained model in a room with a size of
3.2 ×5.5m2 ﬁlled with objects. 5 different object layouts are
tested and in each scene, 10 episodes with random starting
points are evaluated. One example scene is shown in Fig. 8.
The time limit of each episode is 2 minutes. In total, we
conduct 50 experiments for 100 minutes. The experiments
can be seen in the supplementary video.
We quantitatively evaluate our model in real-world scenes
from two perspectives: the number of collisions and distance
(trajectory length). The number of collisions is the summa-
tion of the times that the robot hit walls or obstacles in one
scene over the 10 episodes, reﬂecting the basic ability to
avoid obstacles. On the other hand, there are cases where
the robot always rotates in place or just goes through a small
region, which is unlikely to hit anything but not consistent
with the goal. Thus we measure the trajectory length that
the robot traverse. The experimental results are shown in
TABLE III. As we can see, the performance of the model
is stable and only 2 collisions happen in 3 scenes. Another
observation is the mean of the trajectory length decreases
with the number of objects, reﬂecting that the robot is more
careful in complicated environments and takes more action
in adjusting its pose.
Fig. 9 gives the trajectories of the 10 episodes in all 5
test scenes. As we can see, our policy is robust and can be
generalized to real-world scenarios. The robot can traverse
most of the areas while keeping a safe distance to the objects.
The robot can even reach some complex regions and move
out of them, for example, the dead end at the bottom right


## PDF page 7
Fig. 9.
Trajectory demonstrations from Scene 1 to Scene 5 in real-world experiments. Each scene is tested for 10 times and trajectories are indicated
with different colors. The collisions are indicated in red circles. The TurtleBot can traverse most of the free space while avoiding obstacles.
Fig. 10.
Global map and local observation example. Left ﬁgure shows a
global map where an agent is exploring a house. Right ﬁgure is the input to
the network. Uncertain areas, walls and free spaces are indicated in black,
white and gray color, respectively.
corner in Scene 2. This experiment demonstrates that the
experience generated in PseudoSLAM can be applied to real-
world situations and make the training process more efﬁcient.
C. Autonomous Exploration
In this part, we demonstrate the effectiveness of topolog-
ical information through robot exploration task. As justiﬁed
in [8], the spatial knowledge can be utilized to reason about
unknown spaces in indoor environments and we use such
knowledge to guide the exploration process.
Autonomous exploration refers to the process of searching
for unknown areas. In our experiment, the robot is expected
to discover as much area as possible to collect more infor-
mation within a ﬁxed time limit. Thus the reward function is
deﬁned as rt = αrs, where rs is the newly discovered area at
time t, encouraging the robot to move towards the unknown
areas. Since the main focus of this experiment is on utilizing
2D layout information, all the training and testing houses are
empty without adding any obstacles. We split HouseExpo
into training and testing set with 24, 588 and 10, 538 maps,
respectively. The agent only observes a local rectangular map
around it, as demonstrated in Fig. 10. Such an observation is
rotation-invariant where the agent is always facing forward.
We compare our method with a random policy where each
action has an equal possibility of
1
3 to be selected. The
network structure is the same as Section IV-B but the state
length l is 4 m. We record the explored area within 200 steps
as the measurement of exploration.
The simulation result is shown in Fig. 11. The solid curves
Fig. 11.
Explored area in 10, 538 testing houses. The data has been sorted
in ascending order of house areas.
represent smoothed results with a window size 20. The
House ID (x-axis) is sorted in ascending order according
to their total areas. The groundtruth house area is indicated
in black. By comparing our model with random policy, it
is evident that our model performs much better with much
higher traversed areas in all the 10, 538 houses, indicating
that the spatial structures can be learned and transferred to
new environments.
V. CONCLUSIONS
In this paper, we build HouseExpo, a large-scale indoor
layout dataset, and PseudoSLAM, an efﬁcient simulation
platform to facilitate applying learning-based methods to
mobile robots. The effectiveness of our dataset and sim-
ulation platform is veriﬁed via simulation and real-world
experiments.
Apart from tasks mentioned in Section IV, we believe
our dataset can also contribute to a number of other tasks,
such as room segmentation, graph-bashed structure reasoning
and path planning [26], [27], and scale up the diversity for
algorithm evaluation.
At the same time, there is some future work to be done.
One concern is how to optimally use the topological infor-


## PDF page 8
mation. In our autonomous exploration experiment, only the
local observation (a local map around the robot) is utilized.
Since the sizes of houses vary a lot, it is impractical to
directly feed the whole global map into convolutional neuron
networks. It could be investigated how to represent the topol-
ogy information. Another direction is incorporating further
levels of control hierarchies. Take autonomous exploration
problem as an example, the data-driven approach makes a
long-term plan and designates a goal based on its experience
and a local planner then plans a path and drives the robot to
the goal.
ACKNOWLEDGMENT
This project is supported by the Hong Kong RGC GRF
grants #14200618 awarded to Max Q.-H. Meng.
REFERENCES
[1] D. Silver, J. Schrittwieser, K. Simonyan, I. Antonoglou, A. Huang,
A. Guez, T. Hubert, L. Baker, M. Lai, and A. Bolton, “Mastering the
game of go without human knowledge.” Nature, vol. 550, no. 7676,
p. 354, 2017.
[2] D. Zhu, T. Li, D. Ho, and Q. H. Meng, “Deep reinforcement learning
supervised autonomous exploration in ofﬁce environments,” in IEEE
International Conference on Robotics and Automation (ICRA), 2018.
[3] T. Li, J. Pan, D. Zhu, and M. Q. . Meng, “Learning to interrupt:
A hierarchical deep reinforcement learning framework for efﬁcient
exploration,” in 2018 IEEE International Conference on Robotics and
Biomimetics (ROBIO), 2018, pp. 648–653.
[4] L. Tai, G. Paolo, and M. Liu, “Virtual-to-real deep reinforcement
learning: Continuous control of mobile robots for mapless navigation,”
in IEEE/RSJ International Conference on Intelligent Robots and
Systems (IROS), 2017, pp. 31–36.
[5] Y. Zhu, R. Mottaghi, E. Kolve, J. J. Lim, A. Gupta, L. Fei-Fei, and
A. Farhadi, “Target-driven visual navigation in indoor scenes using
deep reinforcement learning,” in IEEE International Conference on
Robotics and Automation (ICRA), 2017, pp. 3357–3364.
[6] R. Bormann, F. Jordan, W. Li, J. Hampp, and M. H¨agele, “Room
segmentation: Survey, implementation, and analysis,” in IEEE Inter-
national Conference on Robotics and Automation (ICRA), 2016, pp.
1019–1026.
[7] M. Mielle, M. Magnusson, and A. J. Lilienthal, “A method to segment
maps from different modalities using free space layout maoris: map of
ripples segmentation,” in IEEE International Conference on Robotics
and Automation (ICRA), 2018, pp. 4993–4999.
[8] P. J. Alper Aydemir and J. Folkesson, “What can we learn from 38,000
rooms? reasoning about unexplored space in indoor environments,” in
IEEE/RSJ International Conference on Intelligent Robots and Systems
(IROS), 2012, pp. 4675–4682.
[9] S. Song, F. Yu, A. Zeng, A. X. Chang, M. Savva, and T. Funkhouser,
“Semantic scene completion from a single depth image,” IEEE Con-
ference on Computer Vision and Pattern Recognition (CVPR), 2017.
[10] G. Brockman, V. Cheung, L. Pettersson, J. Schneider, J. Schul-
man, J. Tang, and W. Zaremba, “Openai gym,” arXiv preprint
arXiv:1606.01540, 2016.
[11] E. J. Whiting, “Geometric, topological & semantic analysis of multi-
building ﬂoor plan data,” Ph.D. dissertation, Massachusetts Institute
of Technology, 2006.
[12] S. Bai, F. Chen, and B. Englot, “Toward autonomous mapping and
exploration for mobile robots through deep supervised learning,” in
IEEE/RSJ International Conference on Intelligent Robots and Systems
(IROS), 2017, pp. 2379–2384.
[13] C. Wang, L. Meng, T. Li, C. W. De Silva, and M. Q.-H. Meng,
“Towards autonomous exploration with information potential ﬁeld in
3d environments,” in IEEE International Conference on Advanced
Robotics (ICAR), 2017, pp. 340–345.
[14] A. Chang, A. Dai, T. Funkhouser, M. Halber, M. Niessner, M. Savva,
S. Song, A. Zeng, and Y. Zhang, “Matterport3D: Learning from RGB-
D data in indoor environments,” International Conference on 3D
Vision (3DV), 2017.
[15] F. Xia, A. R. Zamir, Z.-Y. He, A. Sax, J. Malik, and S. Savarese,
“Gibson env: real-world perception for embodied agents,” in Computer
Vision and Pattern Recognition (CVPR), 2018 IEEE Conference on.
IEEE, 2018.
[16] H.-T. Chiang, N. Malone, K. Lesser, M. Oishi, and L. Tapia, “Path-
guided artiﬁcial potential ﬁelds with stochastic reachable sets for mo-
tion planning in highly dynamic environments,” in IEEE International
Conference on Robotics and Automation (ICRA), 2015, pp. 2347–
2354.
[17] S. Suzuki et al., “Topological structural analysis of digitized binary
images by border following,” Computer vision, graphics, and image
processing, vol. 30, no. 1, pp. 32–46, 1985.
[18] P. E. Hart, N. J. Nilsson, and B. Raphael, “A formal basis for the
heuristic determination of minimum cost paths,” IEEE transactions on
Systems Science and Cybernetics, vol. 4, no. 2, pp. 100–107, 1968.
[19] G. Grisetti, C. Stachniss, and W. Burgard, “Improved techniques for
grid mapping with rao-blackwellized particle ﬁlters,” IEEE transac-
tions on Robotics, vol. 23, no. 1, pp. 34–46, 2007.
[20] S. Kohlbrecher, O. Von Stryk, J. Meyer, and U. Klingauf, “A ﬂexible
and scalable slam system with full 3d motion estimation,” in IEEE
International Symposium on Safety, Security, and Rescue Robotics
(SSRR), 2011, pp. 155–160.
[21] A. Schaefer, L. Luft, and W. Burgard, “An analytical lidar sensor
model based on ray path information.” IEEE Robotics and Automation
Letters, vol. 2, no. 3, pp. 1405–1412, 2017.
[22] A. Petrovskaya and S. Thrun, “Model based vehicle detection and
tracking for autonomous urban driving,” Autonomous Robots, vol. 26,
no. 2-3, pp. 123–139, 2009.
[23] R. Vaughan, “Massively multi-robot simulation in stage,” Swarm
intelligence, vol. 2, no. 2-4, pp. 189–208, 2008.
[24] V. Mnih, K. Kavukcuoglu, D. Silver, A. A. Rusu, J. Veness, M. G.
Bellemare, A. Graves, M. Riedmiller, A. K. Fidjeland, and G. Os-
trovski, “Human-level control through deep reinforcement learning.”
Nature, vol. 518, no. 7540, p. 529, 2015.
[25] J. Schulman, F. Wolski, P. Dhariwal, A. Radford, and O. Klimov,
“Proximal
policy
optimization
algorithms,”
arXiv
preprint
arXiv:1707.06347, 2017.
[26] J. Wang, M. Q. . Meng, and O. Khatib, “Eb-rrt: Optimal motion plan-
ning for mobile robots,” IEEE Transactions on Automation Science
and Engineering, pp. 1–11, 2020.
[27] J. Wang, W. Chi, C. Li, C. Wang, and M. Q. . Meng, “Neural
rrt*: Learning-based optimal path planning,” IEEE Transactions on
Automation Science and Engineering, pp. 1–11, 2020.
