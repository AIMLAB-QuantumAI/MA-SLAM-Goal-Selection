## PDF page 1

CARE: Cooperative Autonomy for Resilience and Efﬁciency
of Robot Teams for Complete Coverage of Unknown
Environments under Robot Failures
Junnan Song†
Shalabh Gupta†⋆
Abstract—This paper addresses the problem of Multi-robot
Coverage Path Planning (MCPP) for unknown environments
in the presence of robot failures. Unexpected robot failures
can seriously degrade the performance of a robot team and
in extreme cases jeopardize the overall operation. Therefore,
this paper presents a distributed algorithm, called Cooperative
Autonomy for Resilience and Efﬁciency (CARE), which not only
provides resilience to the robot team against failures of individual
robots, but also improves the overall efﬁciency of operation via
event-driven replanning. The algorithm uses distributed Discrete
Event Supervisors (DESs), which trigger games between a set of
feasible players in the event of a robot failure or idling, to make
collaborative decisions for task reallocations. The game-theoretic
structure is built using Potential Games, where the utility of each
player is aligned with a shared objective function for all players.
The algorithm has been validated in various complex scenarios
on a high-ﬁdelity robotic simulator, and the results demonstrate
that the team achieves complete coverage under failures, reduced
coverage time, and faster target discovery as compared to three
alternative methods.
Index
Terms—Multi-robot
system,
Self-organization,
Re-
silience, Autonomy, Coverage path planning
1. INTRODUCTION
The search and coverage operations of autonomous robots
have widespread applications such as ﬂoor cleaning, lawn
mowing, oil spill cleaning, crop cutting and seeding, mine
countermeasures, ocean ﬂoor inspection. These operations
require Coverage Path Planning (CPP) [1][2][3][4][5], where
a coverage path is needed for the robot to completely cover
the search area while avoiding obstacles and having minimum
overlapping trajectory to minimize the total coverage time.
Thus far, several CPP algorithms have been reported in
literature [6][7] and a brief review is provided in Section 2.
A. Motivation
Although many CPP methods are available when using a
single robot, only a limited body of work has focused on Multi-
robot Coverage Path Planning (MCPP). A popular control
architecture in the existing MCPP methods is to split the
overall workload into multiple tasks, and then use some single-
robot CPP method for coverage in each task [8][9].
However, since the robots typically operate in uncertain
environments, they are prone to different failures such as
sensor or actuator malfunctions, mechanical defects, loss
† Department of Electrical and Computer Engineering, University of
Connecticut, Storrs, CT, USA.
⋆Corresponding Author (email id: shalabh.gupta@uconn.edu)
Figure 1: Concepts of resilience and efﬁciency of a robot team
of power [10]. The consequences of these failures include
coverage gaps, loss of critical data, performance degradation
(e.g., missed detections of targets), prolonged operation time,
and in extreme cases overall mission failure. For example,
coverage gaps in mine countermeasure operations can leave
undetected underwater mines which are serious threats to
traversing vessels. It is therefore critical that the robot team is
resilient to failures, in the sense that it can sustain the overall
team operation and protect the mission goals (e.g., complete
coverage) even in presence of a few robot failures [11].
The role of resilience is to assure system-level survivability
and fast recovery to normalcy from unanticipated emergency
situations (e.g., robot failures). In the context of the MCPP
problem, a resilient robot team is expected to autonomously
re-organize the active robots in an optimal manner to complete
the unﬁnished tasks of failed robots.
Secondly, it is also important that the robot team operates
efﬁciently. Typically, due to incorrect, incomplete or lack of a
priori knowledge of the environment, the initial task allocation
may be sub-optimal. As a result, some robots may ﬁnish
their tasks earlier and become idle, which is a waste of their
resources. Thus, it is critical that the robot team autonomously
reallocates these idling robots in an optimal manner to assist
other robots to reduce the total coverage time.
Fig. 1 illustrates the above concepts of resilience and
efﬁciency. Fig. 1a shows an example of resilience where the
neighbors of a failed robot proactively negotiate to decide
whether any of them should leave its current task to ﬁll the
coverage gap. Fig. 1b shows an example of efﬁciency where a
group of robots that have ﬁnished (or are close to ﬁnish) their
current tasks negotiate to optimally reallocate to new tasks or
to help other robots in their existing tasks.
arXiv:1905.12191v1  [cs.RO]  29 May 2019


## PDF page 2

2
B. Challenges
The challenges associated with the problem of resilient and
efﬁcient MCPP are presented below.
• Scalability: The MCPP algorithm should be scalable to
accommodate a growing number of tasks and/or robots,
thus making a distributed control structure appropriate.
• Optimization factors: The optimization for task realloca-
tion must consider the following factors:
1) Task worths, which can be quantiﬁed by the ex-
pected number of undiscovered targets (e.g., crops
to cut or mines to discover) in the tasks.
2) Probabilities of success of the available robots in
ﬁnishing the contested tasks, which depend on var-
ious factors including their current energy levels,
the costs of traveling to the contested tasks, and the
costs of ﬁnishing those tasks.
• Dynamically changing conditions: The conditions of
robots as well as tasks change dynamically during cov-
erage. The task worths decrease as targets are discov-
ered. On the other hand, the robots drain their batteries
during exploration, hence decreasing their probabilities
of success. Therefore, the optimization process must
accommodate these dynamic factors.
• Computation time: First of all, the optimization must be
event-driven, i.e., triggered only in case of failures and/or
idling. Secondly, once the optimization is triggered, the
task reallocation decision must be made in a timely
manner to avoid prolonged coverage time, thus motivating
a local distributed event-focused optimization over only
a subset of available robots and tasks.
• Connection between local and global objectives: Al-
though the local optimization decision can be sub-optimal
for the whole team, it is important that it is still aligned
with the global objectives of the team. In other words,
the local optimization must not only beneﬁt the involved
robots but also the whole team. The objectives include
early detection of remaining targets, reduction in the total
coverage time, and complete coverage.
• Complete coverage: The MCPP algorithm must guarantee
complete coverage of the a priori unknown environment.
C. Our Contributions
To the best of our knowledge, the concept of resilient
coverage has not been adequately addressed in the existing
MCPP methods. Thus, we present a novel online MCPP algo-
rithm for resilient and efﬁcient coverage in a priori unknown
environments, which addresses the challenges discussed above.
The algorithm is called Cooperative Autonomy for Resilience
and Efﬁciency (CARE). For coverage control in each task,
CARE utilizes our previously published ε⋆algorithm [1],
which is a single-robot online CPP algorithm. More details
of the ε⋆algorithm are provided in Section 2.
The CARE algorithm operates in a distributed yet cooper-
ative fashion. Each robot is controlled using a Discrete Event
Supervisor (DES), which triggers games between a set of
feasible players in the event of a robot failure or idling, to
make collaborative decisions for task reallocations. The game-
theoretic structure is modeled using Potential Games [12],
where the utility of each player is connected with a shared
objective function for all players. In case of no failures, CARE
reallocates idling robots to support other robots in their tasks;
hence reduces coverage time and improves team efﬁciency. In
case of robot failures, CARE guarantees complete coverage
via ﬁlling coverage gaps by optimal reallocation of other
robots; hence providing resilience, albeit with a possibly small
degradation in coverage time.
The CARE algorithm has been validated on a high-
ﬁdelity robot simulator (i.e., Player/Stage) in various complex
obstacle-rich scenarios. The results demonstrate that the team
achieves complete coverage under failures and enables faster
target discovery as compared to three alternative methods.
The rest of the paper is organized as follows. Section 2
presents a brief review of the existing MCPP algorithms. Sec-
tion 3 formulates the MCPP problem and Section 4 presents
the details of the CARE algorithm. The results are discussed
in Section 5 and the paper is concluded in Section 6 with
recommendations for future work.
2. RELATED WORK
Existing CPP methods can be categorized as ofﬂine or
online (i.e., sensor-based). Ofﬂine approaches assume the
environment to be a priori known, while online approaches
generate coverage paths in situ based on sensor informa-
tion. Independently, CPP approaches are also described as
randomized or systematic. Random strategies follow simple
behavior-based rules, requiring in some cases no localization
system or costly computational resources. However, they tend
to generate strongly overlapped trajectories, thus unsuitable
for time-critical operations. In contrast, systematic approaches
are typically based on cellular decomposition [13][14] of the
search area into sub-regions, and then adopt certain pre-deﬁned
path pattern (e.g., back and forth) for coverage in each sub-
region; or by partitioning the search area into grid cells and
then constructing potential ﬁeld [15] or spanning trees [16][17]
to generate coverage paths. In our previous work [1], we
presented the ε⋆algorithm for single-robot CPP in unknown
environments. The ε⋆algorithm uses an Exploratory Turing
Machine (ETM) that consists of a 2D multilevel tape formed
by Multiscale Adaptive Potential Surfaces (MAPS). The ETM
stores and updates the explored, unexplored, and obstacle
regions as time-varying potentials on MAPS. By default,
the ETM adopts the lowest level of MAPS to generate the
next waypoint; while it switches to higher levels as needed
to evacuate from a local extremum. It is shown that ε⋆is
computationally efﬁcient for real-time applications, guarantees
complete coverage in unknown environments, and does not
require cellular decomposition of search area using critical
points on obstacles. In CARE, ε⋆is used as the baseline
coverage method by each robot to search within its task.
In terms of MCPP, Batalin and Sukhatme [20] proposed two
local approaches for MCPP in unknown environments, based
on mutually dispersive interaction between robots. Latimer et
al. [21] presented a boustrophedon cellular decomposition-
based approach using a team of circular robots. The robots


## PDF page 3

3
Table I: A comparison of key features with other online MCPP algorithms
CARE
First-responder [9]
Brick & Mortar [18]
ORMSTC [19]
Path Pattern
Back and forth
Back and forth
No obvious pattern observed
Spiral
Resilience
Strategy
Neighbors jointly optimize to
reorganize themselves to
immediately ﬁll the coverage
gap caused by the failed robot if
the optimization criteria are satisﬁed
Wait until some robot
ﬁnishes its task and is
reassigned to ﬁll
the coverage gap
Remaining robots continue re-
gularly. The coverage gaps be-
come extra workloads. May pro-
duce strongly overlapped paths
due to the looping problem
Neighbors extend their trees
to ﬁll the coverage gap of
the failed robot, but the approach
is not proactive and the already
explored area by the failed
robot is scanned again
No-idling
Strategy
The idling robot and its near-ﬁnishing
neighbors jointly optimize to help
other robots to reduce coverage
time and collect more worth early
Idling robots are
reallocated to new
tasks that maximize
their own utility
None
None
Optimization
Factors
Estimated worths of contested
tasks, remaining reliability and
traveling time of live robots
Unexplored portion of
tasks and traveling
time of robots
None
None
operate together, but can split up into smaller teams when
cells are created or completed. Rekleitis et al. [22] presented
a distributed auction-based cooperative coverage algorithm,
where the whole space is partitioned into tasks of ﬁxed height
and width, and robots utilized the Morse decomposition based
single-robot CPP algorithm to search within each task. Sheng
et al. [23] proposed a multi-robot area exploration method
with limited communication range, where the waypoint of
each robot is computed using a distributed bidding mechanism
based on frontier cells. The bids rely on the information
gain, communication limitation, and traveling costs to frontier
cells. Rutishauser et al. [24] presented a distributed coverage
method using miniature robots that are subject to sensor and
actuator noise. Xu and Stentz [25] presented the k-Rural
Postman Problem (k-RPP) algorithm to achieve environmental
coverage with incomplete prior information using k robots,
that seeks to equalize the lengths of k paths. Bhattacharya
et al. [26] generalized the control law towards minimizing
the coverage functional to non-Euclidean spaces, and pre-
sented a discrete implementation using graph search-based
algorithms for MCPP. Karapetyan et al. [27] presented two
approximation heuristics for MCPP in known environments,
where the search area is divided into equal regions and exact
cellular decomposition based coverage was used to search
each region. Later, these methods were improved to consider
vehicle kinematic constraints [28]. Yang et al. [29] proposed an
online neural network based MCPP approach. In their method,
the discovered environment was represented according to the
dynamic activity landscape of the neural network, which is
used to compute robot waypoints; and robots treat each other
as moving obstacles during operation.
However, the above-mentioned algorithms have not ad-
dressed the problem of resilience in MCPP. In this regard,
Agmon et al. [19] presented a family of Multi-robot Spanning
Tree Coverage (MSTC) algorithms, where the Online Robust
MSTC (ORMSTC) algorithm enables each robot to incremen-
tally construct a local spanning tree to cover a portion of the
whole space. If some robot fails, its local tree is released and
taken over by its neighbors, but the already explored region
of the failed robot must be scanned again. Also, the tree
grows on the scale of 2 × 2 cells, while if any cell within
such larger cell is occupied by obstacles, the whole larger cell
would not be covered, thus leading to incomplete coverage.
Zheng et al. [30] presented a polynomial-time Multi-Robot
Forest Coverage (MFC) algorithm that computes tree covers
for each robot with trees of balanced weights, and they showed
the superiority of MFC in time to MSTC via simulations;
however, their algorithm does not consider failures. Song
et. al. [9] presented the First-Responder (FR) cooperative
coverage strategy, where early completed robots are reassigned
to available new tasks that can maximize their own utility.
However, this algorithm is not proactive, i.e., the coverage
gaps caused by robot failures will not be ﬁlled until some other
robots complete their tasks. Ferranti et. al. [18] presented the
Brick and Mortar (B&M) algorithm, where the waypoint of
each robot is computed locally based on the states of cells
in the neighborhood. The idea behind B&M is to gradually
thicken the blocks of inaccessible cells (i.e., visited or wall
cells), while maintaining the connectivity of accessible cells
(i.e., explored or unexplored cells). An unexplored cell can be
marked as explored or visited, where the latter is allowed if it
does not block the path between any two accessible cells in the
neighborhood. The waypoint gives priority to the unexplored
cell in the neighborhood, which has the most inaccessible
cells around it. When some robot fails, the remaining robots
continue regularly and the coverage gap becomes an extra
workload; however, their method may produce redundant
coverage due to the looping problem.
Research Gap: Although resilience concepts have been
discussed in robot design [31], robot damage detection and
recovery [32], ﬂocking of robot teams [33] and networked
control systems security under attacks [34], there is a scarcity
of efforts that deal with the resilient coverage using multiple
robots. Some of above-mentioned papers considered robot
failures during coverage, however, their remedy was to simply
release the coverage gaps to the remaining team, without
optimization over the criticality (i.e., available worth) of such
coverage gaps and the reliability of remaining robots. Thus,
they are not proactive in ﬁlling the coverage gaps immediately
if they satisfy optimization criteria, they wait until some other
robots ﬁnish their tasks. In this regard, this paper presents
a game-theoretic method for resilient and efﬁcient coverage
that incorporates these optimization factors while making
event-driven proactive task reallocations. Table I presents a
comparison of the key features of the CARE algorithm with
the other relevant online MCPP algorithms.


## PDF page 4

4
3. PROBLEM DESCRIPTION
This section presents the description of the robots, the
MCPP problem and the performance metrics.
A. Description of the Robots
Let V = {v1,v2,...vN} be the team of N ∈N+ robots, which
are unmanned autonomous vehicles, as shown in Fig. 2. It is
assumed that each robot is equipped with:
• a localization device (e.g., GPS) or a SLAM [35] system
for operations in GPS-denied environments;
• a range detector (e.g., a laser) to detect obstacles within
a radius rs ∈R+;
• a task speciﬁc sensor for performing the desired task; and
• a wireless communication device for (periodic or event-
driven) information exchange between all pairs of robots.
The communication is assumed to be perfect.
The robots continuously deplete the energies from their bat-
teries; thus, their reliability is assessed based on the remaining
energy as presented below.
Battery Reliability: Each robot vℓ∈V, is assumed to
carry a battery whose reliability [36], denoted as Rvℓ(t),
can be computed as Rvℓ(t) = 1 −F(t), where F(t) is the
probability of battery being drained up to time t. Typically, the
state-of-charge of a battery can be model using the realistic
Kinetic Battery Model (KiBaM), which takes into account
many important non-linear properties of batteries such as the
rate-capacity effect and the recovery effect [37]. It is shown
in [38] that with KiBaM, F(t) follows a S-shaped curve when
operating under different stochastic workload models (e.g., the
on/off model and the burst model). The S-shaped curve can
be approximated using a sigmoid function [36]. As such, the
reliability of a robot vℓis given as:
Rvℓ(t) =
1
1+eρ0(t−ρ1) ,
(1)
where ρ0 and ρ1 indicate the curvature of the growth part and
the inﬂection point, respectively. Their exact values depend on
the choice of batteries. More details on the selection of these
parameters are presented in Section 5.
B. The MCPP Problem
The search area R ⊂R2 is assumed to be a planar ﬁeld
whose borderline is deﬁned either by a hard barrier (e.g.,
walls or obstacles) or by a soft boundary (e.g., sub-area of
a large ﬁeld). A ﬁnite but unknown number of obstacles with
arbitrary shapes are assumed to populate this area, but their
exact locations and shapes are a priori unknown.
For the purpose of coverage path planning, a tiling T =
{τα ⊂R2,α = 1,...|T |} is constructed to cover R, i.e. R ⊆
S|T |
α=1 τα, as shown in Fig. 2. Each τα ∈T is called an ε-
cell, which is a square-shaped cell of side length ε ∈R+. The
tiling is formed as minimal such that all ε-cells are disjoint
from each other, i.e., τ◦
α
Tτ◦
β = /0, ∀α,β ∈{1,...|T |},α̸ = β,
where ◦denotes the interior; and the removal of any single
ε-cell from T will destroy the covering.
The tiling T is partitioned into three sets: i) obstacle (T o),
ii) forbidden (T f ), and iii) allowed (T a). While the cells in
Figure 2: Example of a search area and its tiling. A team of 3 robots are
scanning in three different tasks R1, R2 and R3. Robots are equipped with
lasers for obstacle mapping.
T o are occupied by obstacles, the cells in T f create a buffer
around the obstacles to prevent collisions due to inertia or large
turning radius of the robots. Due to lack of a priori knowledge
of the environment, the obstacle cells and forbidden cells are
discovered online using sensor measurements. The remaining
cells are allowed, which form the free space Ra = S
τα∈T a τα
that is desired to be covered.
For distribution of multiple robots, an initial task allocation
is required. Thus, the tiling T is grouped into M disjoint
regions {Rr ⊂T : r = 1,...M}, s.t. R = SM
r=1 Rr. Each region
Rr is regarded as one task and is referred as task r. Fig. 2
shows an example of the area with M = 3 tasks. Each robot
can work on one task at a time, but one task can be assigned
to multiple robots. Note that M may not be equal to N.
Remark 3.1. The problem of optimal space partitioning into
disjoint tasks and optimal initial robot allocations may require
consideration of several factors (e.g., obstacle distribution,
robot capabilities, and terrain types (or bathymetry)) and is
beyond the scope of this paper. Here, we assume that no a
priori knowledge of the environment is available, thus the
tasks are made of equal sizes. However, as more information is
obtained during exploration, event-driven task re-allocations
are performed for performance improvement.
Deﬁnition 3.1 (Complete Coverage). Let εℓ(k) ∈T be the
ε-cell that is visited and explored by the robot vℓat time k.
Then the robot team V is said to achieve complete coverage,
if ∃K ∈N, s.t. the sequences {εℓ(k),k = 0,...K},∀ℓ= 1,...N,
jointly cover the free space Ra, i.e.,
Ra ⊆
N
[
ℓ=1
K
[
k=1
εℓ(k).
(2)
In other words, the coverage is said to be complete if every
cell in Ra is explored by at least one robot.
Next, it is assumed that each task contains randomly dis-
tributed targets, and their exact numbers and locations are
unknown (details in Section 4-B). However, it is assumed that
the expected number of targets in each task is known, which


## PDF page 5

5
in practice could be obtained by various means such as ﬁeld
surveys, aerial views or prior knowledge from other sources.
Remark 3.2. If the total number and spatial distribution of
targets is known a priori, then complete coverage may not
be necessary and an optimal traversing strategy could be
constructed to ﬁnd all the targets. However, in this paper, we
assume that the planner neither knows the exact number of
these targets, nor their exact locations, thus complete coverage
becomes mandatory to guarantee ﬁnding all the targets.
Due to non-uniform spatial distribution of targets and ob-
stacles within each task, the targets are discovered at unequal
rates by all robots. Thus, at any point of time all tasks could
contain signiﬁcantly different numbers of undiscovered targets.
It is therefore critical that the regions with the maximum
number of targets are scanned earlier and are given priority.
Early detection of targets helps when the mission is terminated
prematurely due to emergencies, failures or other reasons and
also provides mental comfort to the operator. For example,
once the highly utilized areas of a building ﬂoor are cleaned
then other areas could be cleaned gradually at ease.
Furthermore, the robots may suffer from unexpected failures
during the coverage operation due to several reasons (e.g.,
sensor (or actuator) malfunctions, and mechanical defects)
which lead to coverage gaps. Thus, it is important to ﬁll these
coverage gaps by task reallocations of healthy robots. It is
also important that the criticality of the task of the failed
robot, as measured by the expected number of remaining
targets, is evaluated for task-reallocations in comparison with
the existing tasks of healthy robots.
C. Performance Metrics
The quality of multi-robot coverage can be evaluated based
on the following performance metrics:
• Coverage ratio (CR): The ratio of the explored free space
to the total free space, i.e.,
CR =
 ∪N
ℓ=1 ∪K
k=1εℓ(k)

∩Ra
Ra
∈[0,1].
(3)
Note that CR < 1 if the coverage gaps caused by robot
failures are left unattended.
• Coverage time (CT): The total operation time of the team.
This is measured by the last robot that ﬁnishes its task.
• Remaining reliability (RR): The remaining reliability of
all live robots at the end of the operation.
• Number of Targets Found (NoTF): The total number of
targets discovered by the whole team.
• Time of Target Discovery (ToTD): The time for the whole
team to discover a certain percentage of all targets. Note
that the time of discovering all targets is less than or equal
to the coverage time. Only in the limiting case, when the
last target is discovered in the last visited cell by the
robot that stops last, the coverage time will be equal to
the ToTD for all targets.
The objective of MCPP is to achieve CR = 1 (even under a
few robot failures), while minimizing CT, minimizing ToTD,
and maximizing RR.
4. CARE ALGORITHM
The CARE algorithm addresses the above-mentioned MCPP
problem via facilitating distributed event-driven task realloca-
tions. In CARE, a set of local robots jointly re-plan their task
assignments in two situations: (1) when a robot has ﬁnished
its current task, or (2) when a robot has failed and is detected
as non-responsive. The replanning algorithm employs a game-
theoretic formulation, which computes the task worths and the
success probabilities for each participating robot-task pair as
optimization factors for optimal task reallocations. The task
worths are measured by their expected number of undiscovered
targets, while the probabilities of success of robot-task pairs
are computed based on the robots’ battery reliabilities, travel
times, and predicted times to ﬁnish the contested tasks.
CARE utilizes a distributed yet cooperative control archi-
tecture, where each robot vℓ∈V is controlled by a Discrete
Event Supervisor (DES) that is modeled as a ﬁnite state
automaton [39].
A. Discrete Event Supervisor
The DES as shown in Fig. 3 is deﬁned below.
Deﬁnition 4.1 (DES). The DES, denoted as H, is a determin-
istic ﬁnite state automaton represented by a 5-tuple as follows
H = (X,E,δ,x0,Xm),
where:
• X = {ST,WK,NG,RG,ID,FL,SP} is the set of states,
where ST ≡‘Start’, WK ≡‘Working’, NG ≡‘No-idling
Game’, RG ≡‘Resilience Game’, ID ≡‘Idle’, FL ≡
‘Failed’ and SP ≡‘Stop’.
• E = {e0,e1,...e7} is the ﬁnite set of events.
• δ : X × E →X is the partial state transition function. It
is deﬁned from one state to another if and only if there
exists an arrow connecting them carrying an event.
• x0 = ST is the initial state.
• Xm = {SP,FL} is the set of marked states, which means
a robot can either stop after ﬁnishing all the tasks or it
may fail unexpectedly.
While the states ST, ID, FL and SP are self-explanatory,
the operations in states WK, NG and RG are described as
follows. In state WK, the supervisor H of robot vℓadopts the
ε⋆algorithm [1] for online coverage within its own task. Since
no a priori information is available, all cells are initialized as
unexplored. As the robot explores its task, it updates these
cells as explored, obstacles and forbidden as suitable to track
the progress of exploration [40]. This information is then
periodically shared and synchronized with other robots such
that each robot maintains a symbolic map of the entire region.
In states RG and NG, H triggers the Optimizer to play
resilience games and no-idling games, respectively. The ob-
jective of resilience games is to optimally re-organize the
neighbors of the failed robot to immediately ﬁll the coverage
gap, if it contains higher worth; while for no-idling games, the
objective is to optimally reallocate the idling robot and its near-
ﬁnishing neighbors to help other robots to reduce coverage
time and collect more worth early. Details of Optimizer
functionality are explained later in Section 4-B.


## PDF page 6

6
Figure 3: The discrete event supervisor in the CARE algorithm
Events and State Transitions: The events in E enable state
transitions in H, which are explained below. First, we deﬁne:
1) rc : V →{1,...M} to be the allocation function that
indicates the current task allocations of robots;
2) tc : {1,...M} →[0,∞) to be the remaining time required
to complete a given task by its assigned robots;
3) nU : {1,...M} →N to be the number of unexplored cells
in a given task.
Now, consider a robot vℓ∈V that is currently working in
task rc(vℓ). Event e0 is generated when vℓis turned on, and H
moves to the state WK to start searching in task rc(vℓ) using
the ε⋆algorithm.
Event e1 is produced if any of its neighbor robot fails.
This transitions H to the state RG, that in turn invokes the
Optimizer to play the resilience game to generate a task
reallocation decision for vℓ. Failure of a robot is detected
using a standard mechanism based on heartbeat signals [41].
Each robot periodically broadcasts heartbeat signals, and also
listening from others. Then a neighbor robot is detected as
failed if its message is not received by vℓconstantly for
a certain period of time T0 ∈R+. To ensure robustness to
false alarms, its failure is further conﬁrmed if the majority of
κ2 ∈N+ neighbors detect its failure. Event e2 occurs as soon
as task rc(vℓ) is completed, i.e., the number of unexplored
cells in task rc(vℓ), denoted as nU(rc(vℓ)), becomes 0. Event
e2 moves H to the state NG, where the Optimizer is called to
play the no-idling game for ﬁnding a new task for vℓ.
Event e3 appears if the Optimizer assigns a new (or current)
task to robot vℓ, which drives H back to the state WK to search
in the assigned task; otherwise if no task is assigned, event
e4 is generated that moves H to the state ID and the robot
becomes idle. Event e5 is produced if some neighbor robot just
completed its task and triggered the no-idling game, while vℓ
is close to ﬁnish task rc(vℓ), i.e., tc(rc(vℓ)) ≤η ∈R+, hence
ready to reallocate after ﬁnishing the current task. Speciﬁcally,
tc(rc(vℓ)) = nU(rc(vℓ))
ω
, where ω ∈R+ is the speed of tasking a
cell by the assigned robots. Then again, H comes to the state
NG and the Optimizer is invoked to compute for a new task.
Event e6 occurs when the entire area R is covered, by
satisfying Eq. (2). This happens when no unexplored cells are
left in the whole region, i.e., ∑M
r=1 nU(r) = 0. This moves H
to the terminal state SP and the coverage is complete. At last,
event e7 is generated if vℓitself is diagnosed as failed by its
own diagnosis, and H moves to the state FL. An advanced
failure diagnostic tool is beyond the scope of this paper.
B. Distributed Optimizer
The Optimizer is invoked by the supervisor H to compute
reallocation decisions under two conditions: (i) H reaches RG
state upon detection of a neighbor failure (i.e., event e1); or
(ii) H reaches NG state upon completion of its own task (i.e.,
event e2), or completion of a neighbor’s task (i.e., event e5).
Speciﬁcally, the Optimizer is built based on the concept of
Potential Games [12], which have the following advantages:
(i) at least one Nash Equilibrium is guaranteed to exist, (ii)
several learning algorithms are available (e.g., the Max-Logit
algorithm [42][43]) that can converge fast to the optimal
equilibrium, and (iii) the utility of each player is perfectly
aligned with a globally shared potential function, thus as each
player seeks to increase its own utility, the potential function
is simultaneously improved and maximized upon reaching the
optimal equilibrium.
Before presenting the details of the Optimizer, we list the
various useful parameters in Table II. Some mathematical
preliminaries are presented below.
Preliminaries: A game G in strategic form [44] consists of:
• A ﬁnite set of players P = {Pi ∈V : i = 1,...|P|}, which
includes all available robots that could be reallocated.
• A non-empty set of actions Ai associated to each player
Pi. In this paper, each action ai ∈Ai corresponds to
the index of an available task, and the action set is
assumed identical for all players, i.e., Ai = Aj = ˜A,
∀i, j ∈{1,...|P|}.
• The utility function associated with each player Pi, de-
ﬁned as Ui : AP →R, where AP = A1 × ... × A|P|
denotes the set of joint actions for all players.
The utility function computes the payoff that Pi can receive
by taking an action ai ∈Ai, given that the rest of the players
jointly select a−i ∈A−i, where A−i := A1 × ... × Ai−1 ×
Ai+1 × ... × A|P|. A joint action of all players aP ∈AP is
often written as aP = (ai,a−i).
Deﬁnition 4.2 (Nash Equlibrium). A joint action a⋆
P =
(a⋆
i ,a⋆
−i) ∈AP is called a pure Nash Equilibrium if
Ui(a⋆
i ,a⋆
−i) = max
ai∈Ai
Ui(ai,a⋆
−i), ∀Pi ∈P.
(4)


## PDF page 7

7
Table II: List of key parameters in CARE
Parameter
Description
N
Total number of robots
M
Total number of tasks
ρ0
Curvature of the growth part in battery model
ρ1
Inﬂection point in battery model
u
Robot traveling speed
ω
Robot tasking speed
λr
Expected number of targets in task r
η
Threshold to identify robots that are close to
ﬁnishing their tasks
γ
Threshold to identify incomplete tasks with
sufﬁcient work left
κ1
Neighborhood size in no-idling games
κ2
Neighborhood size in resilient games
Deﬁnition 4.3 (Potential Games). A game G in strategic form
with action sets {Ai}|P|
i=1 together with utility functions {Ui}|P|
i=1
is a potential game if and only if, a potential function φ : AP →
R exists, s.t. ∀Pi ∈P
Ui(a′
i,a−i)−Ui(a′′
i ,a−i) = φ(a′
i,a−i)−φ(a′′
i ,a−i),
(5)
∀a′
i,a′′
i ∈Ai and ∀a−i ∈A−i.
A potential game requires perfect alignment between the
utility of an individual player and the globally shared potential
function φ for all players, in the sense that the utility change
by unilaterally deviating a player’s action is equal to the
amount of change in the potential function. In other words,
the potential function φ can track the changes in payoffs
as some player unilaterally deviates from its current action.
Therefore, if φ is designed as the global objective, then as
players negotiate towards maximizing their individual utilities,
the global objective is simultaneously optimized.
Now, let us present the resilience games and no-idling
games modeled as potential games.
Speciﬁcs of Resilience Games and No-idling Games: Due
to different objectives and triggering conditions, the player set
and action set are fundamentally different for resilience games
and no-idling games. Let Nvℓ
κ denote the set of κ ∈N+ nearest
neighbors of robot vℓ.
• No-idling Game: A no-idling game is triggered when
some robot vid ∈V completes its current task and becomes
idle. Then, it calls its κ1 nearest neighbors vℓ∈Nvid
κ1 that are
close to ﬁnish their tasks to participate in the game. Thus, a
no-idling game comprises of:
• P = {vid}∪{vℓ∈Nvid
κ1 : tc(rc(vℓ)) ≤η}.
•
˜A = {r ∈{1,...M} : tc(r) ≥γ ∈R+}, which contains
incomplete tasks that have sufﬁcient work left to be ﬁn-
ished by their currently assigned robots. If some players
still have some work left in their current tasks, they are
assigned such that they ﬁnish their current tasks before
being reallocated to new tasks.
• Resilience Game: A resilience game is triggered when
some robot v f fails. Then, the κ2 nearest neighbors of v f
are involved in the game to re-optimize their current task
allocations. Thus, a resilience game comprises of:
• P = N
v f
κ2.
•
˜A = {rc(vf )}∪{rc(vℓ),vℓ∈N
v f
κ2 : tc(rc(vℓ)) > η}, which
contains the current tasks of all players and the failed
robot. The condition tc(rc(vℓ)) > η ensures that those
tasks close to be ﬁnished will be completed by their
currently assigned robot and hence not needed to be part
of the game.
Remark 4.1. If there exist other active robots working in the
same task of the failed robot, then they will take over this task
and no resilience game is triggered.
Remark 4.2. When a game is initiated, the information is ex-
changed and synchronized between all players, including their
locations, discovered environment maps, success probabilities
and estimated task worths.
Although the game speciﬁcs are different for the resilience
and no-idling games, they follow the same design of the
potential function and utility function as follows.
Design of Potential Function for Task Reallocations: As
explained earlier in Section 1-B, the players must analyze the
following optimization factors during task reallocation:
1) Task worths, which can be quantiﬁed by the expected
number of undiscovered targets in the tasks.
2) Probability of success of each player to ﬁnish a certain
task, which depends on its current battery reliability, the
cost of traveling to the new task, and the cost of ﬁnishing
the new task.
Thus, the potential function φ for all players in the game
is deﬁned to be the total expected worth [45] obtained by
choosing a joint action aP ∈AP, as follows.
φ(aP) = ∑
r∈˜A
wr

1−∏
Pi∈{P}r

1−pr(Pi)

,
(6)
where {P}r ≜{Pi ∈P : ai = r} denotes the subset of players
that choose the same task r ∈{1,...M} in the joint action
aP; wr is the current available worth of task r; and pr(Pi)
is the success probability of player Pi to ﬁnish task r. The
term p(r) := 1 −∏Pi∈{P}r

1 −pr(Pi)

is the joint success
probability for all players to ﬁnish task r together.
As exploration continues, the conditions of robots and tasks
change dynamically. Thus, the success probability pr(Pi) and
the task worth wr in Eq. (6) must be updated before a game
is played.
Computation of Success Probability: The success proba-
bility pr(Pi) is evaluated online using Eq. (1) as follows.
pr(Pi) = RPi(˜t),
(7)
where RPi(˜t) is the reliability of player Pi at time ˜t, which is
estimated as
˜t = tk +ttr +tr,
(8)
where tk is the total tasking time of Pi since the beginning
until the game was initiated, ttr is the traveling time to task r,
and tr is the estimated time to complete task r. Speciﬁcally,
ttr = Dist(Pi,r)
u
, where Dist(Pi,r) measures the distance between
player Pi’s current location and the centroid of task r, and


## PDF page 8

8
u ∈R+ is the robot’s traveling speed; and the time tr = nU(r)
ω ,
where ω is the speed of tasking a cell by the assigned robots.
In addition, if a robot is selected as a player to ﬁnd a new
task but it still has a small portion left in its current task, then
it would like to ﬁrst ﬁnish this task before being reallocated to
a new one. Hence, an extra term tc is included in Eq. (8) if the
estimated time to complete the unﬁnished part of its current
task rc(Pi) satisﬁes tc(rc(Pi)) ≤η.
Computation of Task Worths: The worth wr in Eq. (6)
indicates the expected number of undiscovered targets in task
r that are available to the players. Let xr be a random variable
that denotes the total number of targets in task r, which is
assumed to follow the Poisson distribution with parameter λr.
Its probability mass function is given as:
Pr
 xr = x

= e−λr · λr
x
x! , x = 0,1,2...
(9)
If ξ targets have been already discovered in task r, then the
estimated remaining number of targets, ˜wr, is computed as:
˜wr =
∞
∑
x=ξ+1
(x−ξ)·e−λr · λr
x
x!
=
∞
∑
x=0
x·e−λr · λr
x
x! −ξ ·
∞
∑
x=0
e−λr · λr
x
x! −
ξ
∑
x=0
(x−ξ)·e−λr · λr
x
x!
By deﬁnition, Poisson distribution has mean λr, i.e., ∑∞
x=0 x·
e−λr · λrx
x! = λr. Also, one has ∑∞
x=0 e−λr · λrx
x! = 1. Thus, ˜wr is
computed as:
˜wr = (λr −ξ)+e−λr ·
ξ
∑
x=0
(ξ −x)· λr
x
x!
(10)
Next, we decide the portion of ˜wr available to the players,
i.e., wr. Since task r may contain some robots currently
working there but are not participating in the task reallocation,
i.e., they are not players, then if a player selects task r, it must
work together with these existing robots. In turn, the maximum
payoff a player could expect from task r becomes less due to
sharing with the existing robots. Let ¯P ≜V \ P denote the
subset of robots that are not players. Similarly, let { ¯P}r be
the set of non-player robots that are currently working in task
r, which have a joint success probability q(r) for task r, i.e.,
q(r) = 1−∏vℓ∈{ ¯P}r
 1−pr(vℓ)

. Then wr is computed as:
wr = ˜wr ·
 1−q(r)

.
(11)
Utility Function of Each Player: In order to form a
potential game, the utility function, together with the potential
function deﬁned in Eq. (6), must satisfy Eq. (5). Since the
utility of a player also depends on the actions taken by the
rest of the players, thus a rule is needed to distribute the total
produced payoff among contributing players. In this regard,
this paper adopts the concept of Marginal Contribution due to
its low computation burden thus feasible for online decision-
making [45].
Deﬁnition 4.4 (Marginal Contribution). The marginal con-
tribution of player Pi in a joint action aP = (ai,a−i) is
MCi = φ(ai,a−i)−φ(/0,a−i),
(12)
where /0 represents player Pi’s null action, indicating no task
is assigned to it.
The utility function is derived as follows. First, substitute
Eq. (6) into Eq. (12), one has:
Ui(ai,a−i) = MCi
= ∑
r∈˜A
wr

1−∏
Pj∈{P}r

1−pr(Pj)

−∑
r∈˜A
wr

1−
∏
Pj∈{P}r\Pi

1−pr(Pj)

= ∑
r∈˜A
wr ·
∏
Pj∈{P}r\Pi
[1−pr(Pj)]
−∑
r∈˜A
wr · ∏
Pj∈{P}r
[1−pr(Pj)]
Note that for any task r not selected by player Pi, i.e., r̸ = ai,
one has {P}r = {P}r \ Pi. Thus, the produced potentials in
these tasks are canceled in the above equation. It can then be
further simpliﬁed as below, where wai is the worth of task ai.
Ui(ai,a−i) = wai ·
∏
Pj∈{P}ai\Pi
[1−pai(Pj)]
−wai ·
∏
Pj∈{P}ai
[1−pai(Pj)]
= wai ·
∏
Pj∈{P}ai\Pi
[1−pai(Pj)]
−wai ·[1−pai(Pi)]
∏
Pj∈{P}ai\Pi
[1−pai(Pj)]
= wai · pai(Pi)·
∏
Pj∈{P}ai\Pi
[1−pai(Pj)]
(13)
Proposition 4.1. The game G with potential function φ of Eq.
(6) and the utility function Ui of Eq. (13) is a potential game.
Proof. Given a joint action a−i, the difference in potential φ
when player Pi deviates its action from a′
i to a′′
i is:
φ(a′
i,a−i)−φ(a′′
i ,a−i)
= (φ(a′
i,a−i)−φ(/0,a−i))−(φ(a′′
i ,a−i)−φ(/0,a−i))
= Ui(a′
i,a−i)−Ui(a′′
i ,a−i)
Thus game G satisﬁes Eq. (5) and it is a potential game.
In this paper, the optimal equilibrium a⋆
P is acquired using
the Max-Logit algorithm [42]. Before any game starts, each
player computes its success probability pr(Pi),∀r ∈˜A using
Eq. (7), and updates the estimated task worth wr,∀r ∈˜A using
Eq. (10). Then, necessary information are communicated and
synchronized as mentioned in Remark 4.2.
Algorithm 1 presents details to acquire a⋆
P in a distributed
manner using Max-Logit. In particular, the initial joint action
aP(1) (line 1) is initialized as follows: for resilience games,
ai(1) is set as the current task rc(Pi) of player Pi, while for
no-idling games, ai(1) is randomly picked from ˜A; then, aP(1)
is determined via synchronization with all other players.
Once a⋆
P is obtained using Algorithm 1, the new task r for
player Pi is set as its action a⋆
i in the equilibrium a⋆
P.


## PDF page 9

9
Algorithm 1: The Optimizer for Pi using Max-Logit [42]
input : wr, pr(Pi),∀r ∈˜A, and Pi ∈P
output: a⋆
P
1 Initialize: set initial joint action aP(1) ∈AP using a
ﬁxed rule, set learning parameter τ
2 for k ←1 to L do
3
Determine randomly if Pi is the single player among
others that may alter its action ai(k);
4
if Pi is not selected then
5
Repeat ai(k +1) = ai(k);
6
Continue;
7
else
8
Select an alternative action ˆai(k) ∈Ai with equal
probability;
9
Compute alternative utility Ui( ˆai(k),a−i(k)) using
Eq.(13);
10
Compute ψ( ˆai) = eUi( ˆai,a−i)/τ;
11
Compute µ = ψ( ˆai)/max{ψ(ai),ψ( ˆai)};
12
Update ai(k +1) as follows:
ai(k +1) =
(
ˆai(m),
with probability µ
ai(m),
with probability 1−µ.
13
Inform ai(k +1) to others Pj, j ∈P\Pi;
14
end
15 end
16 Return a⋆
P = a(k +1).
Post-game Coordination: If multiple robots (including both
existing robots and incoming players) are assigned to the same
task r, it becomes imperative to utilize some strategy to ensure
their safety and efﬁciency when searching together. Let nmax ∈
N+ be the maximum number of robots allowed to work in the
same task at the same time. In this regard, task r is evenly
partitioned into nmax sub-regions, where each sub-region is
only allowed one robot at a time.
Consider some non-player robot vℓ∈{ ¯P}r that is currently
working in task r. It continues as usual but its task is restricted
to the sub-region determined by its current location. This
produces n0 ∈N incomplete sub-regions that are instantly
available to the incoming players. Now consider a player
Pi ∈{P}⋆
r ≜{Pi ∈P : a⋆
i = r} that is also assigned to task
r. It selects the sub-region by following the steps below. First,
it computes its rank in {P}⋆
r based on its success probability.
If it ranks in the top n0 and all other players ranked above it
have selected their new sub-region, then it selects the new
available sub-region for itself that minimizes its traveling
distance. However, if it ranks after n0, it stays temporarily idle
but can later be reactivated to replace any robot in task r should
it fail. Once Pi ﬁnds a new sub-region, its centroid is set as the
movement goal. As described previously, Pi resumes to search
its new sub-region using the ε⋆algorithm upon its arrival, and
its supervisor H transitions to the state WK accordingly.
C. Computational Complexity of the Optimizer
As described above, once the Optimizer triggers a game
involving the player set P and the action set ˜A, the joint action
aP is ﬁrst initialized locally and then synchronized with other
players. This process takes O(|P|) complexity.
Thereafter, the game follows Algorithm 1 in a distributed
manner, which operates in a loop for a user-deﬁned L ∈N+
computation cycles. At each cycle, one player is randomly
selected and is allowed to probabilistically alter its action,
which takes O(|P|) to ﬁnd out if Pi is selected. If not, its
action is repeated, which takes O(1) complexity; otherwise,
Pi ﬁrst randomly chooses an alternative action ˆai ∈˜A with
equal probability, which is O(| ˜A|). Then the associated utility
Ui( ˆai,a−i) is computed using Eq. (13), which takes O(|P|)
complexity. Thereafter, Pi uses ˆai to update its action ai in
a probabilistic manner, which has O(1). At the end of each
cycle, the updated action ai is transmitted to other players,
which requires O(|P|) complexity.
Therefore, in the worst case where Pi is selected in every
cycle, the total complexity becomes O(|P|+L·(3|P|+| ˜A|)).
In comparison, for a centralized optimization algorithm, it
must search over | ˜A||P| possible joint actions, which grows
signiﬁcantly faster as |A| and |P| increase.
D. Connection between Local Games and Team Potential
As discussed earlier, in both resilience games and no-idling
games, the potential function φ is optimized for the set of
players, which form a subset of the robot team. Now, we show
that the increase in φ will directly improve the performance
of the whole team.
To illustrate this, let Φ(a) denote the total team potential that
deﬁnes the total expected worth achievable by the team, where
a = (aP,a ¯P) is the joint action of the team including players
P and non-players ¯P. Note for the non-players, the action a ¯P
simply represent their current tasks. Since the players and non-
players are mixed and distributed over different tasks, the total
team potential Φ(a) is deﬁned as:
Φ(a) =
M
∑
r=1
˜wr

1−∏
vℓ∈{V}r
[1−pr(vℓ)]

,
(14)
where {V}r = {P}r ∪{ ¯P}r is the set of all robots that are
assigned to task r in the joint action a, and the term within the
parentheses on the right hand side computes the joint success
probability to complete task r by all of its assigned robots.
As the players reach the optimal equilibrium, the joint action
becomes a⋆= (a⋆
P,a ¯P) and the team potential becomes Φ(a⋆).
Theorem 4.1. The optimal equilibrium a⋆increases the total
team potential Φ(a), i.e., Φ(a⋆) ≥Φ(a).
Proof. First, let us show that the team potential Φ(a) is
separable by the worth created by the players (i.e., P) and the
rest of the robots (i.e., ¯P). Then we will investigate the change
of Φ due to task reallocation. Now Φ(a) can be decomposed
as follows.
Φ(a) =
M
∑
r=1
˜wr

1−∏
Pi∈{P}r
[1−pr(Pi)]· ∏
vℓ∈{ ¯P}r
[1−pr(vℓ)]

=
M
∑
r=1
˜wr

1−[1−p(r)]·[1−q(r)]

(15)
where p(r) := 1 −∏Pi∈{P}r[1 −pr(Pi)] and q(r) := 1 −
∏vℓ∈{ ¯P}r[1 −pr(vℓ)] are used to denote the joint success


## PDF page 10

10
probability of the players and the rest of the robots that are
assigned to task r in the joint action a, respectively.
Then we can further break down Φ(a) as follows.
Φ(a) =
M
∑
r=1
˜wr

1−[1−q(r)]+ p(r)[1−q(r)]

=
M
∑
r=1
˜wr ·[1−q(r)]· p(r)+
M
∑
r=1
˜wr ·q(r)
=
M
∑
r=1
wr · p(r)+
M
∑
r=1
˜wr ·q(r)
=

∑
r∈˜A
wr · p(r)+ ∑
r/∈˜A
wr · p(r)

+
M
∑
r=1
˜wr ·q(r)
= φ(aP)+ ∑
r/∈˜A
wr · p(r)+
M
∑
r=1
˜wr ·q(r)
(16)
where the second term in the last step is the worth generated
by the players (if any) that would like to ﬁnish the small
unﬁnished part in their current tasks before being reallocated
to new tasks, while the third term indicates the worth generated
by the non-player robots ¯P. The values of both these terms do
not change by games. Since φ(a⋆
P) ≥φ(aP), ∀aP ∈AP, we
have Φ(a⋆) ≥Φ(a).
Game Performance Metrics: The quality of the task
reallocation decision (i.e., a⋆
P for the players and a⋆for the
team) can be evaluated by the worth gain. Note that in any
task reallocation, there is a tradeoff between whether the robot
should continue with its current task or reallocate to a new
task. Thus, where a higher gain implies early detection of
targets. Speciﬁcally, at player-level, the Gain of Players (GP)
is deﬁned as
GP = φ(a⋆
P)−φ(aP)
∑r∈˜A wr
∈[0,1].
(17)
Similarly, at team-level, the Gain of Team (GT) is
GT = Φ(a⋆)−Φ(a)
∑M
r=1 ˜wr
∈[0,1].
(18)
Note that since φ(a⋆
P) ≥φ(aP) and Φ(a⋆) ≥Φ(a), both Gp
and GT are non-negative, which implies that the outcome of a
game results in the gain of worth not only for the players but
also for the whole team. Both GP and GT will be quantitatively
examined in Section 5.
E. Complete Coverage under Failures
The success of ﬁnding all hidden targets relies on the com-
plete coverage of the whole area R. Due to the completeness
of the underlying single-robot coverage algorithm [1], each
task can be fully covered by the assigned robot in ﬁnite time
if it stays alive. Now, let us examine coverage under failures.
Theorem 4.2. The CARE algorithm guarantees complete
coverage in ﬁnite time as long as one robot is alive.
Proof. Consider a robot vℓthat is alive during the whole
operation, whose supervisor H starts with the state WK upon
robot being turned on. We show below that vℓmust reach the
terminal state SP in ﬁnite time, which happens if and only if
∑M
r=1 nU(r) = 0, i.e., complete coverage.
First, as shown in Fig. 3, any cycle between states in H
involves either state NG or RG. Also, a robot can reach the
states NG or RG due to completion of some task or failure
of some robot, respectively. Now, since there are only a ﬁnite
number of robots (i.e., N) and a ﬁnite number of tasks (i.e., M),
each robot can visit these states only a ﬁnite number of times.
Thus, H cannot have any live lock. Moreover, in states NG or
RG, it takes a ﬁnite amount of time to reach an equilibrium
solution using the Max-Logit algorithm. Thus, H will always
switch to either state WK or ID after games. In state WK,
the underlying ε⋆algorithm is used to explore in the current
assigned task rc(vℓ) of robot vℓ. As shown in [1], ε⋆constantly
reduces nU(rc(vℓ)) until task rc(vℓ) is completed in ﬁnite time,
so H can only stay in state WK for ﬁnite time.
Further, in state ID, H can either be invoked to play new
games and hence move to states NG or RG, or it can move
to the state SP upon complete coverage, i.e., ∑M
r=1 nU(r) = 0.
Since the former case can only happen for a ﬁnite number of
times, H will come back to the state ID when no incomplete
task is available to vℓanymore. The same logic applies to all
other active robots. Thus, all active robots including vℓwill
reach state ID in ﬁnite time, which implies that no incomplete
tasks exist, i.e., ∑M
r=1 nU(r) = 0. Then, they all transition to the
terminal state SP and the complete coverage is achieved.
5. RESULTS AND DISCUSSION
The CARE algorithm was validated on the high-ﬁdelity
robotic simulation platform called Player/Stage [46] using a
computer with 3.40 GHZ CPU and 16 GB RAM. The Player
provides a software base whose libraries contain models of
different types of robots, sensors and actuators. On the other
hand, Stage is a highly conﬁgurable robot simulator.
In this section, we present the performance of the CARE
algorithm in three complex obstacle-rich scenarios. The search
area R of size 50m×50m, was partitioned into a 50×50 tiling
consisting of ε-cells of size 1m×1m. The R was partitioned
into M = 10 tasks {Rr : r = 1,...10}, each of size 10m×25m.
Each task r ∈{1,...10} was initially assigned with one robot,
and a maximum number of nmax = 4 robots were allowed
to search together in one task. Each task r contained an
unknown number of targets distributed randomly according
to the Poisson distribution with mean λr ∈{1,...32}.
A team of N = 10 Pioneer 2AT robots was simulated, where
each robot has dimensions of 0.44m×0.38m×0.22m, and was
equipped with 16-beam laser scanners with a detection range
of rs = 5m. The kinematic constraints of the robot, such as the
top speed of 0.4m/s and the minimum turn radius of 0.04m,
were included in the simulation model. The tasking speed was
set as ω = 0.32cells/s. The parameters ρ0 and ρ1 in the battery
reliability model are chosen such that each robot can ﬁnish one
and two tasks with more than 0.9 and 0.4 remaining reliability,
respectively. Speciﬁcally, based on the size of each task (250
cells) and the robot tasking speed, it takes ∼780s to ﬁnish an
obstacle-free task. Then, using Eq. (1):


## PDF page 11

11
(
1
1+eρ0(780−ρ1)
= 0.9
1
1+eρ0(2×780−ρ1)
= 0.4 ,
which lead to ρ0 ∼3.0 × 10−3 and ρ1 ∼1400s. Then, con-
sidering stochastic uncertainties in the initial battery charging
conditions, these parameters are generated on different robots
using Gaussian distributions, s.t., ρ0 ∼N(3×10−3,7.5×10−5)
and ρ1 ∼N(1400,35), where the standard deviation is chosen
as 2.5% of the corresponding mean value.
Initially, due to lack of a priori knowledge of the environ-
ment, all ε-cells are initialized as unexplored, and as the robot
explores the environment, the obstacle and forbidden cells are
discovered and updated accordingly. The game parameters are
chosen as: κ1 = 6 and κ2 = 3, and in Max-Logit, the number of
computation cycles is set as L = 50 and learning parameter is
τ = 0.05. The other parameters η and γ are chosen as follows.
We set η such that it corresponds to less than 4% of the time
to ﬁnish one task, i.e., 780×4% = 31.2s. Thus, robots which
have only 4% of the task left will participate as players for
no-idling games. Similarly, we set γ such that it corresponds to
over 25% of the time to ﬁnish one task, i.e., 780×25% = 195s.
Thus, tasks which have still more than 25% unexplored area
become contested tasks. Hence, further rounding up we used
η = 30s and γ = 200s.
A. Scenario 1: No Failures but Some Robots Idle
Fig. 4a presents the cooperative coverage of a complex
islands scenario. A total number of 107 targets were distributed
randomly in the ﬁeld. No failure appeared throughout the
whole search, while two no-idling games were triggered to
reallocate early completed robots to reduce the coverage time.
Each subﬁgure in Fig. 4a, i.e., Fig. 4a(1)∼4a(8), is comprised
of a top ﬁgure showing the trajectories of robots by different
colors, and a bottom ﬁgure showing the corresponding overall
symbolic map of the entire search area R, which is periodi-
cally synchronized and merged by all live robots. The different
colors in the symbolic map represent the following regions: i)
light green for obstacles, ii) medium green for unexplored, iii)
dark green for explored with no obstacles, and iv) yellow for
the forbidden region around the obstacles.
Fig. 4a(1) shows that the robots started exploration and used
their on-board sensing systems to explore the a priori un-
known environment. Fig. 4a(2) shows that the robots continue
searching within their assigned tasks. Fig. 4a(3) shows the
instance when robot v10 ﬁnished task 10 and triggered a no-
idling game G1. The player set was formed as P = {v5,v10},
where v5 was near ﬁnishing its task. At that moment, tasks
3, 4, 7 and 9 still had a lot of area unexplored and required
signiﬁcant time to ﬁnish by their currently assigned robots,
thus they formed the action set ˜A = {3,4,7,9}. The optimal
equilibrium of G1 reassigned v5 and v10 to task 4 and task
9, respectively. Because task 10 was already completed, v10
immediately traveled to its new task 9, while v5 had to ﬁrst
ﬁnish the remainder of its current task 5 before moving to task
4. Since there was a robot v9 currently working in task 9, the
post-game coordination strategy was used to further partition
task 9 into nmax = 4 sub-regions. As observed in Fig. 4a(4), v10
selected the closest sub-region in the upper right corner and
searched in parallel with v9. Similar post-game coordination
was performed when v5 joined to search with v4 in task 4.
Later, another no-idling game G2 was triggered when v6
ﬁnished task 6, as shown in Fig. 4a(5). The player set was
formed as P = {v2,v6}, where v2 was near ﬁnishing its task.
Since tasks 4 and 9 have been assigned with extra robots after
game G1, the estimated time to ﬁnish these tasks dropped
signiﬁcantly, hence they were excluded from game G2. The
tasks 3 and 7, however, still required signiﬁcant time to ﬁnish,
thus they formed the action set
˜A = {3,7}. The optimal
equilibrium of G2 in turn reassigned v2 and v6 to task 3 and
task 7, respectively, as shown in Fig. 4a(6). It is observed in
Fig. 4a(7) that, robot v2 selected the upper right sub-region
of task 3 and continued searching in parallel with robot v3,
while robot v6 joined robot v7 to search task 7 in a similar
fashion. Finally, complete coverage was achieved with all
targets discovered, as shown in Fig. 4a(8).
Fig. 4b summarizes the speciﬁcs and performance of the two
games. As observed, the player-level worth gain GP reached
54.23% and 92.45% in games G1 and G2, respectively, which
means that after task reallocations, the idling robots can expect
a higher number of targets from the remaining tasks. At the
team-level, GT is 3.29% for G1 and 2.42% for G2, thus the
whole team also beneﬁts from the task reallocations.
B. Scenario 2: Some Robots Fail and Some Idle
Fig. 5a presents a more complex scenario where two robots
failed unexpectedly during operation. A total number of 106
targets were randomly distributed in the ﬁeld.
Fig. 5a(1) shows that the robots start exploration while using
their on-board sensing systems to discover the environment.
Fig. 5a(2) shows that robot v7 failed unexpectedly and a re-
silience game G1 was triggered involving κ2 = 3 of its closest
neighbors. The player set was formed as P = {v2,v6,v8}. The
action set consisted of the current tasks of all players, as well
as the task belonging to the failed robot, i.e., ˜A = {2,6,7,8}.
As seen in Fig. 5a(3), the optimal equilibrium of G1 imme-
diately reallocated v8 to drop its current task and help v7,
because task 7 has a much higher expected worth even at
the expense of traveling. Later, as shown in Fig. 5a(4), robot
v4 failed too, which initiated the second resilience game G2.
Similarly, robots v3, v5 and v9 were the closest neighbors,
hence they formed the player set P = {v3,v5,v9}. The action
set was ˜A = {3,4,5,9}. As observed in Fig. 5a(5), the optimal
equilibrium of G2 lead v3 to drop its task 3 and immediately
transition to help v4, in pursuit of a higher worth task. Since
tasks 3 and 8 were dropped by their initially assigned robots
after games G1 and G2, thus they are available to any future
no-idling games. Fig. 5a(6) shows that robot v6 has just
completed its task and triggered the third no-idling game G3.
It called the other robot v1 to join G3, which was close to
ﬁnish task 1. Thus the player set was P = {v1,v6}. The action
set ˜A = {3,8} included tasks 3 and 8 that were assigned with
no robot. No other region had sufﬁcient task left. The optimal
equilibrium of G3 reallocated v1 and v6 to task 3 and task 8,


## PDF page 12

12
(a) Coverage trajectories and corresponding symbolic map of the environment map using CARE
(b) Summary of game speciﬁcs and performances
Figure 4: Scenario 1: Incremental discovery and efﬁcient coverage using CARE.


## PDF page 13

13
(a) Coverage trajectories and corresponding symbolic map of the environment map using CARE
(b) Summary of game speciﬁcs and performances
Figure 5: Scenario 2: Incremental discovery and efﬁcient coverage using CARE.


## PDF page 14

14
(a) CARE
(b) Non-cooperative Coverage
(c) First-responder Coverage
(d) Brick and Mortar
Figure 6: Scenario 1: Comparison of coverage trajectories using different online multi-robot coverage methods
557.9
694.3
667.4
1411.5
CARE Non-Co.
FR
B&M
300
600
900
1200
1500
(a) Coverage Time (CT)
1.00
1.00
1.00
1.00
CARE Non-Co.
FR
B&M
0
0.5
1
(b) Coverage Ratio (CR)
CARE Non-Co.
FR
B&M
0.2
0.4
0.6
0.8
1
0.93
0.93
0.93
0.71
max
mean
min
(c) Remaining Reliability (RR)
107
107
107
107
CARE Non-Co.
FR
B&M
0
60
120
(d) Number of Targets Found (NoTF)
70% targets
80% targets
90% targets
100% targets
300
400
500
600
700
CARE
Non-Co.
FR
B&M
(e) Time of Target Discovery ToTD
Figure 7: Scenario 1: Comparison of coverage performance using different online multi-robot coverage methods
respectively, as seen in Fig. 5a(7). Finally, complete coverage
was achieved with all targets found, as shown in Fig. 5a(8).
Fig. 5b presents the details of all games. It is observed that
GP is 37.64% for G1 and 36.98% for G2, thus via event-
driven task reallocations, the neighbors of the failed robot can
re-organize to compensate for the loss of expected worth due
to robot failures. Also, GP is 91.16% for game G3, hence
the idling robots can expect to discover more targets from
the remaining tasks after task reallocation. Accordingly, GT
is 15.22%, 16.19% and 5.25% for games G1, G2 and G3,
respectively. Thus, the whole team also beneﬁts from each
task reallocation.
C. Performance Comparison with Alternative Methods
Now, we examine the performance of CARE as compared to
three other online multi-robot coverage methods, including: (1)
Non-cooperative (Non-Co.) strategy, where each robot covers
its own task using the ε⋆algorithm without cooperation upon
task completion or robot failures; (2) modiﬁed First-responder
(FR) strategy [9], where robots that ﬁnish early would selﬁshly
seek for new tasks that can maximize their own utility using
Eq. (13); and (3) Brick and Mortar (B&M) algorithm [18].
The performance metrics of the alternative methods have been
examined in both scenarios using the same initial conditions.
The time measured in performance metrics is in seconds.
1) Scenario 1: Figs. 6a∼6d show the robot trajectories for
Scenario 1 using CARE and the three alternative methods.
Since there was no failure in this scenario, complete coverage
was achieved using all methods. The corresponding perfor-
mance metrics are shown in Fig. 7.
As seen in Fig. 7a, CARE requires the least coverage time
(CT), which saves 694.3−557.9
694.3
≈19.65% in time as compared
to using the Non-Co method. Similarly, CARE saves about
16.41% and 60.47% in time as compared to using the FR and
B&M methods, respectively. The signiﬁcant savings in CT are
due to the no-idling games that reallocated early completed
robots v2, v5, v6, and v10 in an optimized way.
Moreover, due to lack of cooperation, the Non-Co. method
requires a much higher CT than CARE and the FR method. In
the FR strategy, since early completed robots selﬁshly selects
their new tasks that can maximize their own utility, robot v6
ended up picking task 3 upon ﬁnishing task 6, which contains


## PDF page 15

15
(a) CARE
(b) Non-cooperative Coverage
(c) First-responder Coverage
(d) Brick and Mortar
Figure 8: Scenario 2: Comparison of coverage trajectories using different online multi-robot coverage methods
807.6
804.7
978.4
1451.1
CARE Non-Co.
FR
B&M
500
1000
1500
(a) Coverage Time (CT)
1.00
0.89
1.00
1.00
CARE Non-Co.
FR
B&M
0
0.5
1
(b) Coverage Ratio (CR)
CARE Non-Co.
FR
B&M
0.2
0.4
0.6
0.8
1
0.87
0.90
0.85
0.80
max
mean
min
(c) Remaining Reliability (RR)
106
78
106
106
CARE Non-Co.
FR
B&M
0
40
80
120
(d) Number of Targets Found (NoTF)
70% targets
80% targets
90% targets
100% targets
350
550
750
950
1150
1350
No further targets found
due to no collaboration
after failure
CARE
Non-Co.
FR
B&M
(e) Time of Target Discovery (ToTD)
Figure 9: Scenario 2: Comparison of coverage performance using different online multi-robot coverage methods
higher worth even at the expense of long traveling time (see
Fig. 6c). In this regard, the FR method presents higher CT
than CARE. Further, due to lack of task partitioning as well
as the looping problem, the B&M method generated strongly
overlapped trajectories that leads to the highest CT.
Fig. 7c shows the minimum, mean and maximum remaining
reliability (RR) among all live robots as the operation ended.
It is seen that, although CARE shares the same mean RR with
the Non-Co. and FR methods, it has the smallest difference
between minimum and maximum RR of all robots, which
implies a more balanced battery depletion for different robots.
In contrast, the B&M method presents the smallest mean RR
due to the highest CT.
As for the number of targets found (NoTF), since CR = 1
in this scenario, all 107 hidden targets were found using all
methods, as shown in Fig. 7b∼7d.
Fig. 7e shows the time of target discovery (ToTD). It is seen
that at each percentage of targets found, CARE always requires
the least time, thus leading to the fastest target discovery
progress as compared to other methods. This is due to the
optimized task reallocations of early completed robots v2, v5,
v6 and v10 after playing no-idling games G1 and G2. Note
that the time in ToTD when 100% targets are discovered, is
different from CT, because robots should continue searching
in unexplored regions towards complete coverage.
2) Scenario 2: Figs. 8a∼8d show the robot trajectories
using CARE and the three alternative methods for Scenario
2. The corresponding performance metrics are presented in
Fig. 9. In this scenario, two robots of v4 and v7 failed dur-
ing operation. The alternative methods were evaluated using
the same failing condition, i.e., the same robots failed after
traveling for the same amount of time.
As shown in Fig. 9a, CARE saves about 17.46% and
44.35% in CT as compared to using the FR and B&M meth-
ods, respectively. This is due to the no-idling game G3 that
reallocated early completed robots v1 and v6 in an optimized
manner; while in the FR method, the initially assigned tasks of
the failed robots were left unattended until some other robot
completes its task. Again, the B&M method has the highest
CT due to strongly overlapped trajectories.
Fig. 9c shows the RR of live robots at the end of the team
operation. It is seen that, CARE has a higher mean RR, as well


## PDF page 16

16
as the smallest difference between minimum and maximum RR
of all live robots, as compared to the FR and B&M methods.
Also, since tasks 4 and 7 were left unattended after robots v4
and v7 failed, the Non-Co. method has the highest mean RR.
As shown in Fig. 9b, coverage was incomplete (CR = 0.89)
using the Non-Co. method, while all other methods achieved
CR = 1. Accordingly, a total number of 28 hidden targets were
missed using the Non-Co. method, while all other methods
successfully discovered all 106 targets, as shown in Fig. 9d.
Fig. 9e shows the performance of ToTD, where CARE
again shows the fastest target discovery progress as compared
to other methods. This is mainly because after playing the
resilience games G1 and G2, robots v3 and v6 immediately
determined to drop their current tasks and search tasks 4 and
7 when robots v4 and v7 failed, respectively, in pursuit of a
much higher expected worth than their current tasks. Also, the
Non-Co. method only collected around 73.6% of all targets at
the end of the team operation due to incomplete coverage.
D. Effects of Parameters on Coverage Performance
This section evaluates the effects of different parameters
on the coverage performance. Speciﬁcally, we vary the values
of N, λr, κ1 and κ2, while keeping the values of all other
parameters constant. The performance metrics presented in
Section 3-C are used for evaluations.
1) Team Size (N): We examine the effectiveness of CARE
when different number of robots are deployed to search the
same area R. For this purpose, we present Scenario 3, where
teams of N = 4, 6, 8 and 10 robots were deployed to cover
the same 10 tasks, as shown in Fig. 10. Fig. 10a, Fig. 10b,
Fig. 10c and Fig. 10d present the coverage trajectories at
different time instants for N = 4, 6, 8, and 10, respectively. The
scenario setup is kept the same across all simulations, where
robot v4 fails after it travels for the same amount of time. As
seen in Fig. 10a(1), Fig. 10b(1), Fig. 10c(1) and Fig. 10d(1),
a resilience game was initiated upon failure of v4, and its
neighbor v3 immediately dropped its task 3 to help v4, due to
a higher expected worth. Later several no-idling reallocations
occurred and in all cases complete coverage was achieved.
Moreover, it is seen that with a smaller N, task reallocation
appears more often. As shown in Fig. 10a(4), Fig. 10b(4),
Fig. 10c(4) and Fig. 10d(4), the total coverage time clearly
decreases when N increases.
Table III presents the corresponding coverage performances.
It is seen that with smaller N, since each robot must cover
more tasks, the average RR of all live robots become smaller.
Also, the minimum and maximum RR are close to the mean,
which implies the live robots have been operating for similar
amounts of time and robot idling was successfully prevented.
2) Distribution of Targets (λr): Here, we utilize a team of
8 robots to examine the performance of CARE under different
target distributions. Fig. 11 shows the coverage trajectories at
different time instants under three different target distribution
examples. The number of targets in each task r is labeled in
Fig. 11a(1), Fig. 11b(1), and Fig. 11c(1), and λr is set as the
actual number in each task. While the target distributions are
Table III: Effects of varying team size
N
CT
RR
min
mean
max
4
2258.6s
0.071
0.086
0.109
6
1338.2s
0.546
0.610
0.672
8
984.71s
0.777
0.826
0.883
10
747.4s
0.876
0.904
0.926
randomly generated, in particular, the task of the failed robot
v4 has signiﬁcantly different λr in the three examples.
In target distribution example 1, as seen in Fig. 11a, task 4
has sparse targets. When v4 failed, its neighbors v2, v3 and v5
played a resilience game, but none of them was reallocated
to help v4. This is because they can expect higher utility
from their current tasks at the moment. Later, as shown in
Fig. 11a(3), when v1 and v5 ﬁnished, they were reallocated to
tasks 6 and 10 after playing no-idling games, respectively. At
that moment, due to much higher estimated worths in tasks 6
and 10, again none of them was reallocated to task 4. At last,
as seen in Fig. 11a(4), when v2 and v3 ﬁnished, they moved
to task 4 and eventually complete coverage was achieved and
all targets were found.
Fig. 11b shows the coverage trajectories under target dis-
tribution example 2. As compared to the previous example,
now tasks 4 and 5 have slightly more targets, but less targets
are present in tasks 3. Thus, upon failure of v4, v3 was
reallocated to task 4 to pursue a higher utility, as shown in
Fig. 11b(2). Later, multiple no-idling games were played and
the idling robots v2, v7, v8 and v9 were reallocated, as shown
in Fig. 11b(3). Finally, complete coverage was achieved as
shown in Fig. 11b(4).
In target distribution example 3, as shown in Fig. 11c(1),
task 4 has signiﬁcantly more targets, which makes it prioritized
for coverage. In contrast, tasks 3 and 5 have much less targets.
Hence, as seen in Fig. 11c(2), when v4 failed, a resilience
game was initiated involving players v2, v3 and v5; then both
v3 and v5 moved to task 4. Upon reaching task 4, each of them
picked a sub-area and worked in parallel. Thereafter, as shown
in Fig. 11c(3), multiple no-idling games appeared and all the
live robots were reallocated all around to ﬁll the incomplete
tasks. At the end, as shown in Fig. 11c(4), complete coverage
was achieved with all targets found.
Based on the above analysis, it is seen that the target
distribution has a direct impact on the game decisions, which
tends to drive the players to pursue prioritized coverage in
tasks with higher estimated worth in general.
3) Player Set Size Parameters (κ1,κ2): Now, we examine
the effects of neighborhood sizes κ1 and κ2 on the coverage
performance for a team of 8 robots in total. Speciﬁcally, we
focus on two aspects: (1) using a varying κ1 with a ﬁxed κ2;
and (2) using a varying κ2 with a ﬁxed κ1. The team-level
performance metric ToTD is used for evaluation.
First, we ﬁx κ2 = 3 and vary κ1 in Scenario 1. Note that
κ1 describes the neighborhood size in no-idling games, which
is used to deﬁne player set P in Section 4-B. However, the
players within the κ1 neighborhood of the idling robot vid,


## PDF page 17

17
(a) Coverage trajectories using a team of 4 robots (v2,v3,v4 and v5). Robot v4 was failed during exploration
(b) Coverage trajectories using a team of 6 robots (v1,v2,v3,v4, v5 and v9). Robot v4 was failed during exploration
(c) Coverage trajectories using a team of 8 robots (v1,v2,v3,v4, v5, v7, v8 and v9). Robot v4 was failed during exploration
(d) Coverage trajectories using a team of 10 robots (v1,v2,v3,v4, v5, v6, v7, v8, v9 and v10). Robot v4 was failed during exploration
Figure 10: Scenario 3: Coverage trajectories of CARE using a team of 4, 6, 8 and 8 robots


## PDF page 18

18
(a) Target distribution example 1: sparse number of targets in the task of failed robot v4 in a 8-robot team. Tasking sequence of each robot:
v1 : R1 →R6,v2 : R2 →R4,v3 : R3 →R4,v4 : R4,v5 : R5 →R10,v7 : R7 →R6,v8 : R8 →R10,v9 : R9 →R10
(b) Target distribution example 2: medium number of targets in the task of failed robot v4 in a 8-robot team. Tasking sequence of each robot:
v1 : R1 →R6,v2 : R2 →R3,v3 : R3 →R4,v4 : R4,v5 : R5 →R10,v7 : R7 →R3,v8 : R8 →R10,v9 : R9 →R10
(c) Target distribution example 3: dense number of targets in the task of failed robot v4 in a 8-robot team. Tasking sequence of each robot:
v1 : R1 →R6,v2 : R2 →R3,v3 : R3 →R4 →R10,v4 : R4,v5 : R5 →R4 →R5 →R10,v7 : R7 →R6,v8 : R8 →R10,v9 : R9 →R3
Figure 11: Coverage trajectories under different target distributions using a team of 8 robots
must also satisfy another condition of being close to ﬁnish
their current tasks at that moment. Thus, the actual number of
players (i.e., |P|) could be smaller than κ1.
Fig. 12a shows the ToTD when κ1 gradually increases from
2 to 7 in Scenario 1. As described in Section 5-A, in this
scenario, the no-idling games involved v2, v5, v6 and v10 that
ﬁnished earlier than the rest; hence, multiple no-idling games
were initiated containing different subset of these players
depending on the size of κ1. Clearly, it shows that with a larger
κ1, ToTD is reduced at different target discovery percentages.
Moreover, when κ1 = 3,4, and when κ1 = 6,7, ToTD are
overlapping. This is due to the same task reallocation decisions
in the corresponding no-idling games.
Next, we ﬁx κ1 = 6, as was used in the previous scenarios,
and measure ToTD at different target discovery percentages
when κ2 varies from 2 to 7. Fig. 12b shows the results in
Scenario 3, where v4 failed during exploration.
As deﬁned in Section 4-B, the neighborhood size κ2 equals
the number of players for resilience games, i.e., |P| = κ2. Thus,
as v4 failed, a larger κ2 could beneﬁt the team via involving


## PDF page 19

19
70% targets
80% targets
90% targets
100% targets
350
450
550
650
ToTD (s)
1 = 2
1 = 3
1 = 4
1 = 5
1 = 6
1 = 7
(a) ToTD using different κ1 in Scenario 1
70% targets
80% targets
90% targets
100% targets
500
600
700
800
900
1000
ToTD (s)
2 = 2
2 = 3
2 = 4
2 = 5
2 = 6
2 = 7
(b) ToTD using different κ2 in Scenario 3
Figure 12: Time of target discovery (ToTD) using different neighborhood sizes κ1 and κ2
0
0.05
0.1
0.15
Noise Level ( )
0.9
0.92
0.94
0.96
0.98
1
Coverage Ratio
0.996
0.979
0.957
0.997
0.976
0.934
0.997
0.990
0.963
max
mean
min
Scenario 1
Scenario 2
Scenario 3
Figure 13: Coverage ratios at various noise levels over 5 runs/scenario
more players in the resilience game for optimization. Note
that for κ2 = 7, all live robots in the team participated in the
resilience game. It is seen in Fig. 12b that ToTD is reduced
when κ2 increases. Moreover, when κ2 = 2,3,4 and when κ2 =
5,6, the ToTD are almost the same. This is because the same
task reallocation decisions were made in the resilience games.
E. Performance in the Presence of Uncertainties
In practice, uncertainties in the robot sensing systems could
affect the coverage performance. Thus, for uncertainty quan-
tiﬁcation, noise was injected into the measurements of laser,
compass and localization system for each robot. Typically, the
uncertainty in laser measurement is 1% of its sensing range,
while a modestly priced compass can be as accurate as 1o [47].
These errors were simulated with Additive White Gaussian
Noise (AWGN) with standard deviations of σlaser = 1.6cm
and σcompass = 0.5o, respectively. On the other hand, indoor
localization systems [48] can achieve an accuracy of 0.02m,
while Real-Time Kinematic (RTK) based GPS system can be
as precise as 0.05m [47]. Therefore, the uncertainty due to
localization system is investigated using AWGN at various
levels of σ = 0.05m, 0.10m and 0.15m. Fig. 13 shows the
minimum, mean and maximum coverage ratios over ﬁve runs
under different σ for the three scenarios using 10 robots.
F. Computation Time for Task Reallocation
As explained earlier, once a resilience game or no-idling
game is triggered, the Max-Logit algorithm was used to rapidly
2
3
4
5
6
7
8
9
Number of Players
0
1
2
3
4
5
Computation Time (ms)
0.74
1.28
2.48
0.85
1.36
2.70
0.91
1.44
2.89
0.95
1.61
3.31
1.19
1.95
3.56
1.20
2.00
4.03
1.29
2.18
4.31
1.54
2.44
4.48
30 Computation Cycles
50 Computation Cycles
100 Computation Cycles
Figure 14: The computation time for task reallocation
converge to the optimal equilibrium. This section evaluates the
computation time using Algorithm 1 for different numbers of
players (i.e., |P|) and computation cycles (i.e., L).
As an example, Fig. 14 shows the average computation time
of game G1 in Scenario 2 under ﬁve runs. It is observed that
the computation time monotonically increases as more players
are involved; however, due to a distributed computation frame-
work, the slope of growth is gentle. On the other hand, for a
ﬁxed number of players, the computation time is proportional
to the number of computation cycles.
Note that if less players are involved in a resilience game,
a larger number of non-player robots will be able to continue
exploration during the task reallocation computation, which
facilitates a smooth operation under failures; however, a game
with less number of players and tasks may result in a sub-
optimal reallocation decision for the whole team. Therefore,
the selection of game size must consider these tradeoffs.
G. Practical Applications of CARE
Some practical applications of CARE are listed below.
• Cleaning tasks: The ﬂoor cleaning task [49] in a manu-
facturing factory environment is one example where a
team of robots could be assigned to clean up a large
factory ﬂoor containing unmapped obstacles. The spread
of dirt on the ﬂoor can be treated as target distribution
with appropriate modiﬁcations in the formulation, and
based on the day to day experience, the planner could


## PDF page 20

20
get a good estimate of the heavy or light dirty regions
daily. Under these conditions CARE can be implemented
to a team of cleaning robots. Also, it is very much
possible that some robot fails, thus the nearby robots
can be reallocated to help it immediately if needed based
on the task priorities. Other similar cleaning application
examples using multiple robots include shopping malls,
train stations, airports, and commercial buildings.
• De-mining in a hazardous environment (e.g., underwater
mine countermeasures using UUVs [50]): This is an ex-
ample of a non-cleaning time-critical application, where a
robot team is expected to efﬁciently ﬁnd all hidden mines
even under possible failures of a few robots. In this case,
the mines are the targets, and the environment is usually
unknown and dangerous, thus CARE can be practically
useful for efﬁcient and resilient operation.
• Agriculture: There could be coverage applications in
agriculture [51] for seeding and crop-cutting tasks.
6. CONCLUSIONS AND FUTURE WORK
This paper presents a multi-robot coverage algorithm for
resilient and efﬁcient coverage of a priori unknown envi-
ronments. The resilience and efﬁciency of the system are
addressed via event-driven task reallocations, using game
theoretic solutions. The reallocation decisions are determined
by the optimal equilibrium, which is analytically shown to
increase the team potential gain. Further, the efﬁcacy of
this algorithm has been validated in complex obstacle-rich
scenarios on a high-ﬁdelity robotic simulator. The results show
that CARE guarantees complete coverage even in presence of
failures of some robots. Also, it shows superior coverage per-
formances as compared to three alternative methods in terms
of less coverage time and faster target discovery progress.
Future research areas include: i) opportunistic schedul-
ing [52] to enhance the speed of target discovery, ii) extension
of the CARE algorithm to account for restricted communica-
tion, iii) integration of SLAM [53] with multi-robot control in
the absence of localization devices, iv) consideration of threat
levels in different tasks to compute the probability of success,
and v) consideration of motion constraints [54][55] for the
mobile robots.
REFERENCES
[1] J. Song and S. Gupta, “ε⋆: An online coverage path planning algorithm,”
IEEE Transactions on Robotics, vol. 34, pp. 526 – 533, 2018.
[2] A. Xu, C. Viriyasuthee, and I. Rekleitis, “Efﬁcient complete coverage of
a known arbitrary environment with applications to aerial operations,”
Autonomous Robots, vol. 36, no. 4, pp. 365–381, 2014.
[3] A. Bircher, M. Kamel, K. Alexis, M. Burri, P. Oettershagen, S. Omari,
T. Mantel, and R. Siegwart, “Three-dimensional coverage path planning
via viewpoint resampling and tour optimization for aerial robots,”
Autonomous Robots, vol. 40, no. 6, pp. 1059–1078, 2016.
[4] J. Song, S. Gupta, J. Hare, and S. Zhou, “Adaptive cleaning of oil spills
by autonomous vehicles under partial information,” in Proceedings of
the MTS/IEEE OCEANS’13, San Diego, CA, 2013, pp. 1–5.
[5] J. Broderick, D. Tilbury, and E. Atkins, “Optimal coverage trajectories
for a UGV with tradeoffs for energy and time,” Autonomous Robots,
vol. 36, no. 3, pp. 257–271, 2014.
[6] H. Choset, “Coverage for robotics - a survey of recent results,” Annals
of Mathematics and Artiﬁcial Intelligence, vol. 31, pp. 113–126, 2001.
[7] E. Galceran and M. Carreras, “A survey on coverage path planning for
robotics,” Robotics and Autonomous Systems, vol. 61, no. 12, pp. 1258–
1276, 2013.
[8] N. Hazon and G. Kaminka, “On redundancy, efﬁciency, and robustness
in coverage for multiple robots,” Robotics and Autonomous Systems,
vol. 56, no. 12, pp. 1102–1114, 2008.
[9] J. Song, S. Gupta, and J. Hare, “Game-theoretic cooperative cover-
age using autonomous vehicles,” in Proceedings of the MTS/IEEE
OCEANS’14, St. John’s, Canada, 2014, pp. 1–6.
[10] J. Carlson and R. Murphy, “How UGVs physically fail in the ﬁeld,”
IEEE Transactions on Robotics, vol. 21, no. 3, pp. 423–437, 2005.
[11] C. Rieger, D. Gertman, and M. McQueen, “Resilient control systems:
next generation design research,” in Proceedings of the IEEE Conference
on Human System Interactions, 2009, pp. 632–636.
[12] D. Monderer and L. Shapley, “Potential games,” Games and Economic
Behavior, vol. 14, no. 1, pp. 124–143, 1996.
[13] E. Acar and H. Choset, “Sensor-based coverage of unknown environ-
ments: Incremental construction of Morse decompositions,” Interna-
tional Journal of Robotics Research, vol. 21, no. 4, pp. 345–366, 2002.
[14] E. Garcia and P. G. de Santos, “Mobile-robot navigation with complete
coverage of unstructured environments,” Robotics and Autonomous
Systems, vol. 46, pp. 195–204, 2004.
[15] A. Zelinsky, R. Jarvis, J. Byrne, and S. Yuta, “Planning paths of
complete coverage of an unstructured environment by a mobile robot,”
in Proceedings of the International Conference on Advanced Robotics,
Tokyo, Japan, 1993, pp. 533–538.
[16] Y. Gabriely and E. Rimon, “Spanning-tree based coverage of continous
areas by a mobile robot,” Annals of Mathematics and Artiﬁcial Intelli-
gence, vol. 31, pp. 77–98, 2001.
[17] S. Sadat, J. Wawerla, and R. Vaughan, “Fractal trajectories for online
non-uniform aerial coverage,” in Proceedings of the IEEE International
Conference on Robotics and Automation, 2015, pp. 2971–2976.
[18] E. Ferranti, N. Trigoni, and M. Levene, “Brick& Mortar: an on-
line multi-agent exploration algorithm,” in Proceedings of the IEEE
International Conference on Robotics and Automation, 2007, pp. 761–
767.
[19] N. Agmon, N. Hazon, G. Kaminka, M. Group et al., “The giving tree:
constructing trees for efﬁcient ofﬂine and online multi-robot coverage,”
Annals of Mathematics and Artiﬁcial Intelligence, vol. 52, no. 2-4, pp.
143–168, 2008.
[20] M. Batalin and G. Sukhatme, “Spreading out: A local approach to
multi-robot coverage,” in Distributed Autonomous Robotic Systems 5.
Springer, 2002, pp. 373–382.
[21] D. Latimer, S. Srinivasa, V. Lee-Shue, S. Sonne, H. Choset, and A. Hurst,
“Towards sensor based coverage with robot teams,” in Proceedings of
the IEEE International Conference on Robotics and Automation, vol. 1,
2002, pp. 961–967.
[22] I. Rekleitis, A. New, E. Rankin, and H. Choset, “Efﬁcient boustrophedon
multi-robot coverage: an algorithmic approach,” Annals of Mathematics
and Artiﬁcial Intelligence, vol. 52, no. 2-4, pp. 109–142, 2008.
[23] W. Sheng, Q. Yang, J. Tan, and N. Xi, “Distributed multi-robot coordi-
nation in area exploration,” Robotics and Autonomous Systems, vol. 54,
no. 12, pp. 945–955, 2006.
[24] S. Rutishauser, N. Correll, and A. Martinoli, “Collaborative coverage us-
ing a swarm of networked miniature robots,” Robotics and Autonomous
Systems, vol. 57, no. 5, pp. 517–525, 2009.
[25] L. Xu and A. Stentz, “An efﬁcient algorithm for environmental cov-
erage with multiple robots,” in Proceedings of the IEEE International
Conference on Robotics and Automation, 2011, pp. 4950–4955.
[26] S. Bhattacharya, R. Ghrist, and V. Kumar, “Multi-robot coverage and ex-
ploration on riemannian manifolds with boundaries,” The International
Journal of Robotics Research, vol. 33, no. 1, pp. 113–137, 2014.
[27] N. Karapetyan, K. Benson, C. McKinney, P. Taslakian, and I. Rekleitis,
“Efﬁcient multi-robot coverage of a known environment,” in Proceedings
of the IEEE/RSJ International Conference on Intelligent Robots and
Systems, 2017, pp. 1846–1852.
[28] N. Karapetyan, J. Moulton, J. Lewis, A. Li, J. O’Kane, and I. Rekleitis,
“Multi-robot dubins coverage with autonomous surface vehicles,” in
Proceedings of the IEEE International Conference on Robotics and
Automation, 2018, pp. 2373–2379.
[29] S. Yang and C. Luo, “A neural network approach to complete coverage
path planning,” IEEE Transactions on Systems, Man, and Cybernetics,
Part B (Cybernetics), vol. 34, no. 1, pp. 718–724, 2004.
[30] X. Zheng, S. Koenig, D. Kempe, and S. Jain, “Multirobot forest coverage
for weighted and unweighted terrain,” IEEE Transactions on Robotics,
vol. 26, no. 6, pp. 1018–1031, 2010.
[31] M. Tolley, R. Shepherd, B. Mosadegh, K. Galloway, M. Wehner,
M. Karpelson, R. Wood, and G. Whitesides, “A resilient, untethered
soft robot,” Soft Robotics, vol. 1, no. 3, pp. 213–223, 2014.


## PDF page 21

21
[32] S. Koos, A. Cully, and J. Mouret, “Fast damage recovery in robotics
with the t-resilience algorithm,” The International Journal of Robotics
Research, vol. 32, no. 14, pp. 1700–1723, 2013.
[33] K. Saulnier, D. Saldana, A. Prorok, G. Pappas, and V. Kumar, “Resilient
ﬂocking for mobile robot teams,” IEEE Robotics and Automation Letters,
vol. 2, no. 2, pp. 1039–1046, 2017.
[34] H. Sun, C. Peng, T. Yang, H. Zhang, and W. He, “Resilient control
of networked control systems with stochastic denial of service attacks,”
Neurocomputing, vol. 270, pp. 170–177, 2017.
[35] A. Kim and R. Eustice, “Active visual slam for robotic area cover-
age: Theory and experiment,” The International Journal of Robotics
Research, vol. 34, no. 4-5, pp. 457–475, 2015.
[36] A. Islam, A. Alim, C. Hyder, and K. Zubaer, “Digging the innate relia-
bility of wireless networked systems,” in Proceedings of the IEEE Inter-
national Conference on Networking Systems and Security, Bangladesh,
2015, pp. 1–10.
[37] M. Jongerden and B. Haverkort, “Which battery model to use?” IET
Software, vol. 3, no. 6, pp. 445–457, 2009.
[38] L. Cloth, M. Jongerden, and B. Haverkort, “Computing battery lifetime
distributions,” in Proceedings of the Annual IEEE/IFIP International
Conference on Dependable Systems and Networks, Edinburgh, UK,
2007, pp. 780–789.
[39] C. G. Cassandras and S. Lafortune, Introduction to Discrete Event
Systems.
Springer Science & Business Media, 2009.
[40] S. Gupta, A. Ray, and S. Phoha, “Generalized Ising model for dynamic
adaptation in autonomous systems,” Europhysics Letters, vol. 87, no. 1,
p. 10009, 2009.
[41] W. Chen, S. Toueg, and M. Aguilera, “On the quality of service of
failure detectors,” IEEE Transactions on Computers, vol. 51, no. 5, pp.
561–580, 2002.
[42] Y. Song, S. Wong, and K. Lee, “Optimal gateway selection in multi-
domain wireless networks: a potential game perspective,” in Proceedings
of the ACM Annual International Conference on Mobile Computing and
Networking, 2011, pp. 325–336.
[43] H. Dai, Y. Huang, and L. Yang, “Game theoretic max-logit learning
approaches for joint base station selection and resource allocation in
heterogeneous networks,” IEEE Journal on Selected Areas in Commu-
nications, vol. 33, no. 6, pp. 1068–1081, 2015.
[44] R. Myerson, Game theory.
Harvard University Press, 2013.
[45] G. Arslan, J. Marden, and J. Shamma, “Autonomous vehicle-target
assignment: A game-theoretical formulation,” Journal of Dynamic Sys-
tems, Measurement, and Control, vol. 129, no. 5, pp. 584–596, 2007.
[46] B. Gerkey, R. Vaughan, and A. Howard, “The player/stage project: Tools
for multi-robot and distributed sensor systems,” in Proceedings of the
International Conference on Advanced Robotics, vol. 1, 2003, pp. 317–
323.
[47] L. Paull, S. Saeedi, M. Seto, and H. Li, “AUV navigation and localiza-
tion: A review,” IEEE Journal of Oceanic Engineering, vol. 39, no. 1,
pp. 131–149, 2014.
[48] J. L. Fernández, C. Watkins, D. P. Losada, and M. D. Medina, “Evaluat-
ing different landmark positioning systems within the ride architecture,”
Journal of Physical Agents, vol. 7, no. 1, pp. 3–11, 2013.
[49] J. Palacin, J. Salse, I. Valgañón, and X. Clua, “Building a mobile
robot for a ﬂoor-cleaning operation in domestic environments,” IEEE
Transactions on Instrumentation and Measurement, vol. 53, no. 5, pp.
1418–1424, 2004.
[50] K. Mukherjee, S. Gupta, A. Ray, and S. Phoha, “Symbolic analysis of
sonar data for underwater target detection,” IEEE Journal of Oceanic
Engineering, vol. 36, no. 2, pp. 219–230, 2011.
[51] I. Hameed, “Intelligent coverage path planning for agricultural robots
and autonomous machines on three-dimensional terrain,” Journal of
Intelligent & Robotic Systems, vol. 74, no. 3-4, pp. 965–983, 2014.
[52] J. Hare, S. Gupta, and T. Wettergren, “POSE: Prediction-based oppor-
tunistic sensing for energy efﬁciency in sensor networks using distributed
supervisors,” IEEE Transactions on Cybernetics, vol. 48, no. 7, pp.
2114–2127, 2018.
[53] J. Song and S. Gupta, “SLAM based shape adaptive coverage control
using autonomous vehicles,” in Proceedings of the IEEE System of
Systems Engineering Conference, San Antonio, TX, 2015, pp. 268–273.
[54] J. Song, S. Gupta, and T. Wettergren, “T⋆: Time-optimal risk-aware
motion planning for curvature-constrained vehicles,” IEEE Robotics and
Automation Letters, vol. 4, no. 1, pp. 33–40, 2019.
[55] J. Song, S. Gupta, and T. Wettergren, “Time-optimal path planning for
underwater vehicles in obstacle constrained environments,” in Proceed-
ings of the MTS/IEEE OCEANS’17, Anchorage, AK, 2017, pp. 1–6.
