## PDF page 1

PRoID: Predicted Rate of Information Delivery in
Multi-Robot Exploration and Relaying
Seungchan Kim1†, Seungjae Baek2, Micah Corah3, Graeme Best4, Brady Moon5, Sebastian Scherer1
Abstract—We address Multi-Robot Exploration and Relaying
(MRER): a team of robots must explore an unknown environment
and deliver acquired information to a fixed base station within
a mission time limit. The central challenge is deciding when
each robot should stop exploring and relay: this depends on
what the robot is likely to find ahead, what information it
uniquely holds, and whether immediate or future delivery is
more valuable. Prior approaches either ignore the reporting
requirement entirely or rely on fixed-schedule relay strategies
that cannot adapt to environment structure, team composition,
or mission progress. We introduce PRoID (Predicted Rate of
Information Delivery), a relay criterion that uses learned map
prediction to estimate each robot’s future information gain along
its planned path, accounting for what teammates are already
relaying. PRoID triggers relay when immediate return yields
higher information delivery per unit time. We further propose
PRoID-Safe, a failure-aware extension that incorporates robot
survival probability into the relay criterion, naturally biasing
decisions toward earlier relay as failure risk grows. We evaluate
on real-world indoor floor plan datasets and show that PRoID
and PRoID-Safe outperform fixed-schedule baselines, with
stronger relative gains in failure scenarios.
I. INTRODUCTION
Deploying teams of robots to explore unknown environ-
ments has broad applications in robotics, including search
and rescue [1] and infrastructure inspection [2]. While most
early exploration approaches optimize for raw map coverage
[3], [4], practical deployments share a stricter requirement:
acquired information must reach a fixed base station within a
limited mission time [5]. A robot that has mapped an entire
building but fails to return before the deadline provides no
operational value to the human operators waiting at the base.
This motivates a formulation distinct from standard explo-
ration, where the objective is to maximize the information that
actually reaches the base station, not merely the accumulated
information that robots have observed.
At the core of this setting lies a fundamental tradeoff:
how often each robot should return to relay. Frequent relay-
ing delivers data reliably but sacrifices exploration coverage;
exploring until the deadline maximizes coverage but risks
catastrophic data loss if the robot fails before returning. In a
multi-robot team, this tradeoff becomes richer: rather than the
binary choice of relay-now-or-later, a robot can offload relay
This work was supported by Defense Science and Technology Agency
(DSTA) under Contract #DST000EC124000205.
1 Carnegie Mellon University Robotics Institute
2 Ulsan National Institute of Science & Technology
3 Colorado School of Mines
4 University of Technology Sydney
5 Brigham Young University
† Corresponding Author: seungch2@andrew.cmu.edu
Decentralized 
Relay Decisions 
Considering 
Team State
Robot Decides: 
① Explore More or 
② Return to Relay?
Observed Coverage
Predicted Future 
Coverage
Predicted Map
②
①
 
Base Station Collects 
Information from 
Multiple Robots
Fig. 1.
Multi-robot exploration must not only cover unknown environments
but also deliver collected information to a base station in time. PRoID enables
adaptive relay decisions by comparing each robot’s current observed coverage
against its predicted future sensor coverage along the planned path.
duty to a teammate and continue exploring. This flexibility
introduces new complexity–each robot must reason not only
about its own exploration progress and unique information,
but also whether a teammate is better positioned to deliver it.
Prior approaches address parts of this problem but do
not resolve the core challenge. Frontier-based multi-robot
exploration methods coordinate coverage efficiently [3], [4],
but treat all observed data as immediately useful and ignore the
reporting requirement entirely. Rendezvous-based methods [6],
[7] focus on inter-robot information sharing rather than relay
to a fixed base station, and their reliance on fixed schedules or
preplanned meeting locations limits applicability in unknown
environments. Methods that do address the relay decision
more directly, however, all rely on fixed, non-adaptive criteria.
Periodic return strategies [8], [9] relay at fixed intervals
regardless of the environment structure or the team state. Final
relay strategies [10] maximize exploration but are brittle under
failure: a robot that fails before returning loses all accumulated
data. Queue-based approaches [11] using fixed information
arXiv:2604.10433v1  [cs.RO]  12 Apr 2026


## PDF page 2

thresholds fail to account for how relay overhead scales
with environment size. None of these approaches provides an
adaptive, principled criterion for online relay decisions that
considers predicted future gains and team coordination state.
Our key insight is that the relay decision can be framed as a
comparison of information delivery rates: whether returning to
the base now or exploring further first yields more information
delivered per unit time. We introduce the Predicted Rate
of Information Delivery (PRoID), which uses learned map
prediction [12]–[14] to estimate the future information gain
a robot is likely to collect along its planned path, while
also considering what teammates are already relaying. PRoID
compares this predicted future delivery rate against the current
delivery rate and triggers relay when returning immediately is
more efficient (Fig. 1). This allows the robot to adapt online to
its state and the predicted environment structure without any
pre-planned schedule or rendezvous.
We further consider the practically important setting in
which robots may fail during the mission, permanently losing
any information they have not yet delivered. Fixed-schedule
strategies cannot adapt relay decisions to a robot’s growing
failure risk, making them brittle in this setting. We propose
PRoID-Safe, a failure-aware extension of PRoID that incor-
porates the robot’s survival probability into the relay criterion,
naturally adapting its relay decisions to protect accumulated
information as failure risk grows.
In summary, our contributions are:
• We formalize the Multi-Robot Exploration and Relaying
(MRER) problem that explicitly incorporates base station
reporting requirements and robot failure probability.
• We introduce PRoID (Predicted Rate of Information De-
livery), a relay criterion that uses learned map prediction
to estimate each robot’s future information gain along its
planned path, accounting for what teammates are already
relaying, and triggers adaptive online decisions without
pre-planned schedules or rendezvous.
• We propose PRoID-Safe, a failure-aware extension of
PRoID that incorporates survival probability into the re-
lay criterion, remaining robust in failure scenarios where
fixed-schedule baselines degrade significantly.
• We demonstrate through simulation on real-world indoor
floor plans that PRoID and PRoID-Safe outperform
fixed-schedule baselines, with particularly strong im-
provements in failure-prone scenarios.
II. RELATED WORKS
A. Multi-Robot Exploration
Multi-robot exploration has been extensively studied to
cover large unknown environments efficiently. Early work as-
signed targets based on utility functions weighted by distance
and expected coverage [3], [4], or by segmenting the environ-
ments into regions for allocation [15]. Later approaches used
geometric features [16], learned coordination policies [17], or
suboptimality-bounded sequential greedy assignments [18] to
improve coverage efficiency. However, all these methods treat
exploration as the end goal: coverage achieved is assumed
immediately useful, with no model of the requirement that
information must reach a base station within a time limit.
Our work adopts multi-robot frontier-based exploration as
the underlying coverage mechanism, but introduces a relay
criterion that these methods lack.
B. Relay Decision-Making Strategies
Robots exploring unknown environments while acquiring
and sharing information with teammates and a base station
have been studied extensively. A more comprehensive review
of the field is summarized in the survey [19]. One line of work
addresses this by assigning fixed roles to robots: explorers
and relays [5], [20], [21]. Relays traverse the environment
to collect information from explorers and return to the base
station. Although this role-specialized strategy maintains con-
nectivity effectively, it sacrifices exploration capacity since
only a subset of the team actively contributes to coverage.
While [22] proposes dynamic per-iteration role assignment,
it still requires centralized computation at the base station.
Our approach instead enables flexible, fully decentralized role
assignment based on predicted information gain.
An alternative class of approach allows every robot to both
explore and relay—the formulation we adopt. Many existing
systems use fixed or predefined relay strategies: periodic
reconnection [8], [9] is robust but not adaptive to environment
structure or teammates’ progress; final-only strategies [10],
[23] maximize coverage but are brittle under failure—a mid-
mission failure can result in total data loss. Some approaches
predict teammate positions for implicit coordination [24], but
do not directly optimize relay-to-base delivery. Others trigger
relay based on fixed information thresholds [11]. Since all
these fixed-criterion approaches ignore accumulated informa-
tion, exploration potential, and how relay costs scale with
environment size, they lack adaptivity to mission conditions. In
contrast, our approach makes adaptive online relay decisions
based on predicted future information delivery rates.
A related thread of research focuses on rendezvous-based
inter-robot information sharing in unknown environments [6],
[7]. These works primarily employ methods where robots meet
at predefined times or locations to exchange maps or plans,
often treating base station reporting as secondary or leaving
it unmodeled. Our work instead prioritizes base station relay
as the primary objective, enabling opportunistic inter-robot
sharing while maximizing information successfully delivered
to the base station within a given time limit.
C. Map Prediction for Exploration
Map prediction has emerged as a powerful tool for improv-
ing exploration by reasoning about unseen areas [12]–[14],
[25], [26]. The key insight of these works is to train neural
networks on 2D floorplan data, enabling prediction of occu-
pancy and structure beyond observed regions given only the
observed area. Planners then reason about these predictions.
Existing approaches diverge into two main directions: some
focus on identifying regions with high visible utility in the


## PDF page 3

Base Station
Map 
Predictor
Relay 
Handoff
Decide When to Switch Between 
Exploration and Relaying 
Delegated to 
Other Robots
Unreported 
Area
Observed Map
Reported Area
Selected 
Frontier
Predicted
Sensor 
Coverage
Unreported 
Area
Predicted Map
Exploration
Relaying
Communication 
(When in Range)
Robot 1
Robot 2
Robot 3
Compute Rate of 
Information Delivery
Predicted Map with 
Unreported Regions and 
Raycast Results Overlaid
Fig. 2.
Overview of PRoID: robots explore unknown environments and share map data when in range. Each robot tracks its unique unreported information
and continuously evaluates whether to continue exploring or relay to the base, based on comparing current and predicted future rates of information delivery.
predicted space [12], while others aim to reduce prediction
uncertainty itself [13], [25]. A third class of work reasons
jointly to maximize both uncertainty reduction and potential
sensor coverage [14]. Recent advances extend this further by
performing raycasting along the entire path to the robot’s next
waypoint, allowing systems to estimate future sensor coverage
gains [26]. Our work directly leverages this line of research:
we exploit predicted maps and employ raycasting to estimate
future sensor coverage. However, rather than focusing solely
on frontier selection, we use estimated sensor coverage as an
adaptive criterion to determine when a robot should return to
the base station for information relay.
III. PROBLEM FORMULATION
A. Multi-Robot Exploration and Relaying (MRER)
We formulate a decentralized multi-robot exploration and
relaying problem in a 2D indoor environment E ⊂R2, where
n robots {r1,...,rn} explore unknown regions and relay col-
lected information to a base station. Each robot ri is localized
by its 2D position xi,t = (xi,t,yi,t) in a shared global frame; all
robots start from a common initial location x0 at t = 0, and the
base station B remains fixed at xb = x0. Each robot is equipped
with a LiDAR with fixed sensing range l and maintains a local
occupancy grid map Oi,t. Each robot travels at constant speed
v; we assume that travel time between any two positions can
be estimated via A* path length divided by v.
We model communication constraints via a binary function
C : E × E →{0,1}, where C(xi,x j) = 1 indicates that robots
at positions xi,x j can exchange information, and 0 otherwise.
Specifically, communication is permitted when the Euclidean
distance between two positions falls below a threshold d:
C(xi,x j) =
(
1
if ∥xi −xj∥< d
0
otherwise
(1)
When two robots can communicate (C(xi,t,x j,t) = 1), they
fuse their local occupancy maps via set union to produce
a combined map. The same communication model governs
information exchange between a robot and the base station B:
a robot must come within communication range to transmit
its collected data. Upon doing so, it not only uploads its local
map but also receives the current global map maintained at
B. The base station aggregates all received local maps into
a global map Ob(t). The full information-sharing protocol is
described in Sec. IV-A.
The objective of the decentralized multi-robot exploration
and relaying problem is to generate trajectories ζ = {ζ1,..ζn}
that maximize the collective understanding of the environment
at the base station. Specifically, we seek to maximize infor-
mation accumulated in the base station map Ob(T):
argmax
ζ I(Ob(T)),
where I(·) denotes an information metric of the map (e.g.,
coverage), and T is the mission horizon. Note that while
deferring all relay to the mission end maximizes exploration
time, intermediate relays allow robots to receive updated
global maps from the base station, enabling better coordination
and reducing redundant coverage upon resuming exploration.
B. MRER under Probability of Failure
We extend MRER by incorporating robot failure: a robot
may fail at any time during exploration or relaying, perma-
nently ceasing all operation. Any information collected but
not yet transmitted to the base station is then irrevocably lost.
To model the probability of failure, we assume that the
lifetime of each robot follows a Weibull distribution [27]. The
cumulative probability of failure by time t is given by
F(t) = 1−exp

−
 t
λ
k
,
(2)


## PDF page 4

where λ > 0 is the failure timescale parameter and k > 0
governs whether failure risk accelerates over time. The hazard
rate at time t is
h(t) = k
λ
 t
λ
k−1
.
(3)
We assume that each robot has access to the parameters of
this failure model and can therefore incorporate the probability
of failure into its planning and decision-making process.
IV. METHOD
Our approach builds on a frontier-based multi-robot explo-
ration system with map sharing and relay handoff (Sec. IV-A).
On top of this, we introduce PRoID (Predicted Rate of Infor-
mation Delivery), an adaptive relay criterion that compares
each robot’s current rate of information delivery against its
predicted future rate along its planned path (Sec. IV-B, Fig. 2).
PRoID-Safe extends this with a survival-weighted criterion
that biases relay decisions toward earlier return as failure risk
grows (Sec. IV-C).
A. Preliminary: Baseline System Components
The following components are shared across all methods,
including our baselines.
Frontier-based Exploration Framework: Each robot ri fol-
lows a frontier-based exploration strategy:
Fi,t ←EXTRACT(Oi,t)
f ∗
i,t = arg max
f∈Fi,t
SCORE(f).
Frontier cells are defined as the boundary between known
and unknown regions in the occupancy grid map and are
clustered into candidate frontier points Fi,t. The robot selects
the next exploration target by maximizing a scoring function,
which may prioritize proximity (nearest-frontier) or expected
information gain, depending on the configuration. We use the
algorithm of [26] as a frontier scoring function.
Information Sharing and Coordination: If robots ri and rj
satisfy C(xi,t,x j,t) = 1, they share their maps, and update them
by fusing them.
˜Oi j,t = Oi,t ∪Oj,t,
Oi,t,O j,t ←˜Oi j,t.
The fused map is broadcast back to both robots, ensuring a
consistent shared view of the environment. In addition, robots
share their past trajectories ζi,t and current plans πi,t. Let
Ni,t =
[
j̸=i
(ζj,t ∪πj,t)
denote the set of spatial commitments of other robots. Robot
ri penalizes frontier candidates that are within distance ε of
any element in Ni,t by a large value γ, thereby discouraging
redundant exploration of already-committed regions. Formally:
SCORE(f) = SCORE(f)−γ
if
∃p′ ∈Ni,t s.t. ∥f −p′∥≤ε.
We ablate the effect of trajectory and plan sharing in Sec. V.
Relay Handoff: Additionally, we consider a relay handoff
mechanism to improve efficiency. Suppose that robot ri is
(a)
(b)
(c)
R1
R2
Base
Area that R1 Uniquely 
Carries (Unreported Info)
Area that R1 Delegated to 
R2 (now R2 Carries)
Observed Map
Predicted Map
Predicted Map
Keep 
Exploring
Relay to 
Base
Robot 1’s trajectory
Robot 2’s trajectory
Unreported Area
Delegated Area
Predicted Sensor Coverage (Raycast)
Fig. 3.
(a) Robot 1 shares its map with Robot 2, delegating overlapping
coverage (blue) and retaining its unique unreported area (green). (b) Robot
1 estimates predicted sensor coverage along its planned path (orange) and
compares current vs. predicted rate of information delivery–deciding to
continue exploring. (c) After further exploration, the current rate exceeds the
predicted rate, triggering relay to the base station.
currently returning to the base station to relay its collected
information and encounters another robot r j within communi-
cation range. If the distance between r j and the base station
is smaller than that between ri and the base station, i.e.,
if
C(xi,t,x j,t) = 1
&
∥xj,t −xb∥< ∥xi,t −xb∥,
then robot ri transfers all its accumulated information to r j and
delegates the relaying task to r j. After the handoff, robot ri
immediately resumes exploration, thereby reducing idle travel
time and enabling more efficient task allocation within the
team. We ablate this mechanism in Sec. V to quantify its
contribution to overall performance.
Final Return: Regardless of the relaying strategy, all robots
enforce a mission-end guarantee: each robot continuously
tracks the remaining mission time and initiates a final relay trip
once the remaining time equals the estimated travel time back
to the base station, ensuring all accumulated data is delivered
before the mission concludes.
B. Predicting Rate of Information Delivery (PRoID)
We introduce PRoID in two steps: we first define the Rate
of Information Delivery (RoID), then present how to predict
it to drive adaptive relay decisions.


## PDF page 5

Rate of Information Delivery (RoID): While a robot’s infor-
mation gain naturally grows as it explores unknown regions,
mere accumulation of data does not equate to utility; the value
of collected information must be weighed against the time
required to deliver it to the base station.
We define RoID as the ratio of novel, reportable information
to the estimated travel time back to the base station. From
the base station’s perspective, previously reported data is
redundant and provides no additional utility. Furthermore, in
our multi-robot framework, any region already delegated to
another robot through relay handoff (as discussed in Sec. IV-A)
must be excluded from the current robot’s information pay-
load. Thus, the effective information payload Iunreported is
computed by excluding the already-reported cells Oreported,i,t
and the delegated regions Odelegated,i,t:
Iunreported = I(Oi,t \(Oreported,i,t ∪Odelegated,i,t))
(4)
The current Rate of Information Delivery, Γnow, is defined as:
Γnow = Iunreported
tcur→base
(5)
where tcur→base denotes the estimated time required for the
robot to travel from its current position to the base station.
Predicted Rate of Information Delivery (PRoID): Recent
work in indoor exploration [14], [26] has leveraged learned
map prediction models to infer plausible structures beyond
the current observed area. In this work, we adopt the approach
of [26], which enables fast estimation of potential cumulative
sensor coverage over predicted maps. Specifically, each robot
maintains a pretrained map predictor G that infers a completed
map from its local occupancy grid Oi,t:
Mi,t ←G(Oi,t),
where Mi,t denotes the predicted map conditioned on Oi,t.
For a selected frontier f ∗, let πi,t(f ∗) denote the planned
A* path from the robot’s current position to f ∗. To estimate
the anticipated information gain along this path, we simulate
sensor observations over the predicted map Mi,t. For each point
p ∈πi,t(f ∗), we perform ray casting over Mi,t, yielding a set
of visible cells:
ρ(p) ←RAYCAST(p,Mi,t),
∀p ∈πi,t(f ∗).
The overall visibility mask ν along the path is defined as the
union of visible cells obtained from all ray-casting operations:
ν ←FLOODFILL


[
p∈πi,t(f ∗)
ρ(p)

.
The predicted information gain is then defined as
Ipred = I(ν),
where I(·) measures the number of newly observable cells.
The Predicted Rate of Information Delivery is defined as
Γpred = Iunreported +E[Ipred]
tcur→front +tfront→base
,
(6)
where tcur→front denotes the estimated travel time from the
current position to the selected frontier, and tfront→base denotes
the estimated return time from the frontier to the base station.
Since Ipred depends on uncertain map completion, we com-
pute its expectation using an ensemble of predicted maps and
probabilistic ray casting, following [14], [26].
Relay Strategy using PRoID: We compare the current Rate
of Information Delivery (RoID), Γnow, with the Predicted Rate
of Information Delivery (PRoID), Γpred, to determine when a
robot should return to the base station for data relay.
While Γnow measures the efficiency of immediate return,
Γpred measures the expected efficiency of exploring first and
then returning. To balance exploration and relaying efficiency,
we enforce the following decision rule:
Γnow > α Γpred,
(7)
under which the robot terminates exploration and initiates
relay to the base station.
The parameter α ≥1 introduces a conservative bias toward
exploration. It prevents premature returns caused by short-term
fluctuations in predicted gain and accounts for uncertainty in
map prediction and travel time estimation. This threshold-
based comparison can be interpreted as a myopic one-step
lookahead policy that selects between immediate relay and
frontier-conditioned exploration based on normalized informa-
tion return. In Sec. V, we ablate the effect of α.
Fig. 3 illustrates PRoID in action: a robot delegates ob-
served area to a teammate, estimates predicted future coverage
along its planned path, and triggers relay once the current
delivery rate exceeds the predicted rate.
C. Failure-Aware Relaying Strategy (PRoID-Safe)
As defined in Sec. III-B, we consider a Weibull-distributed
failure model, where the instantaneous probability of failure
at time t is governed by the hazard function (Eq. 3) and the
cumulative probability that a robot has failed by time t is given
by F(t) (Eq. 2). Then the corresponding survival function is
S(t) = 1−F(t) = exp

−
 t
λ
k
,
(8)
which represents the probability that the robot remains oper-
ational up to time t.
If the robot immediately returns to the base station, and
the travel time to the base is tcur→base, the probability that the
robot survives until completing the relay is
Snow = S(t +tcur→base).
Alternatively, if the robot first travels to the next selected
frontier, requiring time tcur→front, and then returns from the
frontier to the base station in time tfront→base, the survival
probability becomes
Spred = S(t +tcur→front +tfront→base).
We propose PRoID-Safe, a survival-weighted relaying
strategy that incorporates failure risk into the decision process.
Rather than comparing raw rates of information delivery, the


## PDF page 6

Fig. 4.
Five Test Maps from KTH Indoor Floorplan Dataset [28].
robot evaluates the expected rate of successfully delivered in-
formation by weighting each rate by its corresponding survival
probability. Formally, the robot initiates relay when
Γnow Snow > α Γpred Spred,
(9)
where Γnow and Γpred denote the instantaneous and predicted
rates of information delivery, as defined in Sec. IV-B.
This criterion can be interpreted as a risk-adjusted variant
of Eq. 7. By scaling each rate with the probability of survival
until delivery, the strategy accounts for the possibility that
information collected during extended exploration may never
reach the base due to failure.
V. EXPERIMENTS
We evaluate PRoID and PRoID-Safe across varying team
sizes and failure conditions to assess their effectiveness against
fixed-schedule baselines. Experiments cover both no-failure
and failure-prone scenarios, and include ablations on system
components and hyperparameters.
A. Experimental Setup (Dataset and Metrics)
We built a multi-robot indoor simulator on the KTH floor
plan dataset [28], split into train and test partitions. The
training set fine-tunes an image inpainting network [29] as the
map predictor; all experiments use the test set. The simulator
uses a pixel-to-meter ratio of 10:1 and raycast range l = 20m.
We set the communication range d = 10m. We evaluate across
(i) robot count n ∈{2,3,4,5}, (ii) five test maps (three of
60m×205m and two of 88m×265m) as shown in Fig. 4, and
(iii) five random starting locations per map, giving 25 unique
initial configurations per robot count. For failure scenarios, we
fix k = 1.5 and evaluate two values of λ ∈{1100,900}. We set
the mission horizon T = 1000. We report the coverage ratio
of the base station map at mission end, I(Ob(T))/|E|, which
directly measures the objective defined in Sec. III-A.
B. Baselines and Ablation Study
For baselines, we compare our method against two fixed-
schedule relay strategies:
• Periodic Relay: Each robot relays to the base station at
a fixed interval P, then resumes exploration. We evaluate
P ∈{100,200,300} timesteps.
T=400
T=400
T=400
T=820
T=640
T=880
R1
R2
R3
Information Sharing via 
Intermediate Robot R1 (at T=400)
Robot States at Later Timesteps 
(Representative Moments)
Exploring
Exploring
Relaying
Fig. 5.
(Left) At T = 400, R1 delegates observed area (blue) to R3. R2,
out of range of R3, still learns these areas are delegated via R1. (Right)
Each robot compares unique unreported area (green) against predicted future
coverage (orange). R1 relays (small predicted coverage); R2 explores; R3,
having fully delivered all data, continues exploring.
• Final Relay Only: Each robot explores until the deadline
and returns to the base station only once. This maximizes
exploration time but is brittle under failure.
We further conduct ablation studies on a representative
subset (n = 3 robots, three starting poses per map):
• Relay Handoff: Full system vs. Relay Handoff disabled
• Trajectory and Plan Sharing: With vs. without inter-
robot commitment sharing
• Effect of α: α ∈{1.0,1.2,1.5,2.0} for PRoID
C. Results
As shown in Table I and Fig. 6, in the no-failure scenario,
PRoID outperforms the best periodic baseline (P = 300) by
11.8, 12.4, 10.5, and 7.8 percentage points at n = 2,3,4,5
respectively, and outperforms Final Relay Only by 1.3, 3.4,
and 2.1 percentage points at n = 3,4,5. At n = 2, Final Relay
Only is marginally competitive (58.4% vs. 58.2%): with only
two robots, a relay trip reduces the active exploration force by
half, limiting the benefit of adaptive scheduling. As team size
grows, this overhead diminishes and PRoID’s relay handoff
and coordination advantages become increasingly pronounced.
In failure scenarios, PRoID-Safe consistently outper-
forms all baselines. Against the best periodic baseline (P =
300), PRoID-Safe achieves gains of 9.8 and 12.2 percentage
points at n = 3 and n = 5 under λ = 1100, and 8.6 and 10.6
percentage points under the harsher λ = 900 condition. Final
Relay Only degrades most severely: at n = 2, coverage drops
to just 18.8% (λ = 1100) and 16.5% (λ = 900)—compared
to PRoID-Safe’s 42.8% and 35.7%—as robots frequently
fail before completing the single return trip. While periodic
relay baselines are more resilient since data is delivered
throughout the mission, their fixed schedules cannot adapt to
growing failure risk, and PRoID-Safe maintains consistent
advantages over them across all team sizes and failure rates.
Ablation results are reported in Table II (n = 3, no-failure
scenario). Disabling relay handoff and trajectory/plan sharing


## PDF page 7

Fig. 6.
Quantitative comparison of PRoID against fixed-schedule baselines in the no-failure scenario, and PRoID-Safe in failure-prone scenarios (λ ∈
{1100,900}). Our methods consistently outperform baselines in total information delivered to the base station.
TABLE I
COVERAGE RATIO (%) AT MISSION END, AVERAGED OVER ALL TEST CONFIGURATIONS. BEST RESULTS PER COLUMN IN BOLD.
No Failure Scenario
Failure Scenario (λ = 1100)
Failure Scenario (λ = 900)
Method
n=2
n=3
n=4
n=5
n=2
n=3
n=4
n=5
n=2
n=3
n=4
n=5
Periodic Relay (P = 100)
32.8
41.3
51.5
57.1
24.3
37.4
46.2
48.2
17.7
24.9
44.4
47.1
Periodic Relay (P = 200)
40.9
51.6
59.0
68.2
30.7
45.8
55.8
56.8
21.9
33.7
53.7
56.9
Periodic Relay (P = 300)
46.4
56.0
61.8
65.7
35.7
50.9
58.9
59.2
25.6
35.5
56.6
56.7
Final Relay Only
58.4
67.1
68.9
71.4
18.8
49.1
63.0
66.4
16.5
37.2
53.6
61.0
PRoID (Ours)
58.2
68.4
72.3
73.5
34.0
57.4
65.1
68.2
32.3
42.0
58.3
60.1
PRoID-Safe (Ours)
–
–
–
–
42.8
60.7
68.1
71.4
35.7
44.1
62.9
67.3
both reduce performance, confirming that each coordination
component contributes to performance. For the effect of α,
lower values (α = 1.0,1.2) trigger relay too early and reduce
overall coverage, while α = 2.0 provides the best trade-off.
Fig. 5 illustrates multi-robot coordination behavior in
PRoID. At T=400, R1 acts as an information hub: it delegates
its observed area to R3 (shown in blue on R1’s map), while
R2–out of direct communication range of R3–correctly learns
through R1 that these areas are already delegated. This indirect
propagation extends the effective information-sharing range of
the team beyond pairwise communication. In the right panels,
each robot independently compares its unique unreported area
(green) against predicted future sensor coverage (orange). R1,
whose predicted coverage is small relative to its unreported
data, triggers relay to the base station. R2 continues explor-
ing, maintaining a healthy balance between unreported and
predicted coverage. R3, having already delivered all its data,
carries no unreported area and continues exploring freely–the
ideal outcome of timely relaying.
Fig. 7 illustrates the benefit of PRoID-Safe under robot
failure. In the top panel, a robot operating under Final Relay
Only fails at T=560 before completing its return trip, los-
ing all accumulated data (green) irrecoverably. In contrast,
PRoID-Safe biases relay decisions toward earlier return
by incorporating survival probability: at T=320, although the
standard PRoID criterion would indicate continued explo-
ration (Γnow < αΓpred), the failure-aware criterion triggers
relay (ΓnowSnow > αΓpredSpred), reflecting growing failure risk.
By T=600, the robot has already relayed its data and continues
operating, preserving information that would otherwise be lost.
VI. CONCLUSIONS
We presented PRoID, an adaptive relay criterion for multi-
robot exploration that compares each robot’s current rate of


## PDF page 8

TABLE II
ABLATION STUDY. COVERAGE RATIO (%) AT n = 3, AVERAGED OVER TEST
CONFIGURATIONS (NO-FAILURE SCENARIO).
Configuration
Coverage (%)
System Components
PRoID Full System (Ours)
67.9
w/o Relay Handoff
59.8
w/o Traj. & Plan Sharing
53.5
Effect of α — PRoID
α = 1.0
49.0
α = 1.2
61.1
α = 1.5
66.3
α = 2.0
67.9
T=560
Robot Failure!
T=320
T=600
Final Relay Only
PRoID-Safe
Early relay preserves 
data under failure risk
PRoID would explore; 
PRoID-Safe triggers relay
Fig. 7. (Top) Final Relay Only robot fails at T = 560 before returning, losing
all data. (Middle) At T = 320, PRoID-Safe triggers relay despite Γnow <
αΓpred, as survival probability shifts the criterion (ΓnowSnow > αΓpredSpred).
(Bottom) Data already relayed; robot continues exploring safely.
information delivery against its predicted future rate along
its planned path. By accounting for unique unreported data,
teammate coordination, and learned map prediction, PRoID
enables decentralized relay decisions without fixed sched-
ules or pre-planned rendezvous. Its failure-aware extension,
PRoID-Safe, incorporates survival probability to bias relay
decisions under increasing failure risk. Experiments on real-
world indoor floor plans demonstrate consistent improvements
over fixed-schedule baselines across team sizes and failure
conditions. Future work includes integrating learned naviga-
tion policies, leveraging map predictions to estimate teammate
positions, and validating the approach on real hardware.
APPENDIX
A1. ALGORITHMIC DETAILS
In Alg. 1, we detail the algorithmic procedures of PRoID
and PRoID-Safe.
Algorithm 1 PRoID and PRoID-Safe
Input: Robots Ri (i = 1,2,..,N), Base Station B, Budget T
▷Algorithm runs on each Ri. Starts with Explore mode.
for t = 1 to T:
Oi,t ←RAYCAST(Oi,t−1,xi,t,l)
▷Observe
for ∀j ∈{1,2,..,N} s.t. i̸ = j:
if C(xi,t,x j,t) = 1:
▷Communication Available
Oi,t ←Oi,t ∪Oj,t
▷Combine Observed Maps
Ni,t = S
j̸=i (ζ j,t ∪πj,t)
▷Share Trajectories & Plans
if Ri.mode == Relay and ∥xj,t −xb∥< ∥xi,t −xb∥:
Delegate information from Ri to Rj
▷Relay Handoff
Rj.mode ←Relay, Ri.mode ←Explore
if T −t ≤txi,t→xb:
▷Final Return
Ri.mode ←Relay
if Ri.mode == Explore:
if robot needs to select a new waypoint:
Fi,t ←EXTRACT(Oi,t)
▷Frontiers
Mi,t ←G(Oi,t)
▷Generate Predictions
for frontier f in Fi,t:
score each frontier f using [26]
f.score = f.score−γ if ∃p′ ∈Ni,t s.t. ∥f −p′∥≤ε
f ∗←argmax
f∈F
(f.score)
▷Choose Waypoint
Follow πi,t(f ∗), the A-star path to f ∗
Γnow ←Iunreported/txi,t→xb
▷Compute RoID
▷Compute PRoID:
ρ(p) ←RAYCAST(p,Mi,t),
∀p ∈πi,t(f ∗)
ν ←FLOODFILL(S
p∈πi,t(f ∗) ρ(p))
Γpred ←(Iunreported +E[I(ν)])/(txi,t→f ∗+tf ∗→xb)
if Γnow > αΓpred:
▷PRoID
(or if ΓnowSnow > αΓpredSpred:)
▷PRoID-Safe
Ri.mode ←Relay
if Ri.mode == Relay:
Follow A-star Path to xB
if C(xi,t,xB) = 1:
▷Communication with Base
Report information to B, then Ri.mode ←Explore
Output: Final observed map at base station Ob(T)
A2. HYPERPARAMETER DETAILS
We provide a list of hyperparameters used in our experi-
ments for reproducibility in Tab. A.1
TABLE A.1
HYPERPARAMETERS OF PROID AND PROID-SA F E
parameter
value
Communication Range
d
10m
Raycast Range
l
20m
Frontier penalty distance:
For trajectories εtraj
5m
For plans εplan
10m
Frontier penalty value γ
106
Weibull scale parameter λ (characteristic lifetime)
1100, 900
Weibull shape parameter k (hazard rate growth)
1.5
We further provide a list of hyperparameters used in the
baseline frontier-based exploration algorithm [26] in Tab A.2.


## PDF page 9

TABLE A.2
HYPERPARAMETERS OF PIPE PLANNER [26] (MAP-PREDICTION-BASED
FRONTIER EXPLORATION BASELINE)
Parameter
Value
Number of map predictors in ensemble
3
Probabilistic raycast threshold
0.5
Use distance transform in planning
True
Hypothetical laser range
20m
Number of hypothetical lasers
250
Path sampling interval for raycast
25 points
Minimum frontier region size (pixels)
10
REFERENCES
[1] J. P. Queralta, J. Taipalmaa, B. C. Pullinen, et al., “Collaborative multi-
robot search and rescue: Planning, coordination, perception, and active
vision,” Ieee Access, vol. 8, pp. 191 617–191 643, 2020.
[2] G. Cabrita, P. Sousa, L. Marques, and A. De Almeida, “Infrastruc-
ture monitoring with multi-robot teams,” in Proceedings of the 2010
IEEE/RSJ International Conference on Intelligent Robots and Systems,
IROS, 2010, pp. 18–22.
[3] B. Yamauchi, “Frontier-based exploration using multiple robots,” in
Proceedings of the second international conference on Autonomous
agents, 1998, pp. 47–53.
[4] W. Burgard, M. Moors, C. Stachniss, and F. E. Schneider, “Coordinated
multi-robot exploration,” IEEE Transactions on robotics, vol. 21, no. 3,
pp. 376–386, 2005.
[5] J. De Hoog, A. Jimenez-Gonzalez, S. Cameron, J. R. M. de Dios,
and A. Ollero, “Using mobile relays in multi-robot exploration,” in
Proceedings of the Australasian Conference on Robotics and Automation
(ACRA’11), Melbourne, Australia, 2011, pp. 7–9.
[6] M. Meghjani and G. Dudek, “Combining multi-robot exploration and
rendezvous,” in 2011 Canadian Conference on Computer and Robot
Vision.
IEEE, 2011, pp. 80–85.
[7] K. Song, G. Chen, W. Liu, and Z. Xiong, “Multi-robot rendezvous in
unknown environment with limited communication,” IEEE Robotics and
Automation Letters, vol. 9, no. 11, pp. 9478–9485, 2024.
[8] G. Hollinger and S. Singh, “Multi-robot coordination with periodic
connectivity,” in 2010 IEEE International Conference on Robotics and
Automation.
IEEE, 2010, pp. 4457–4462.
[9] G. A. Hollinger and S. Singh, “Multirobot coordination with periodic
connectivity: Theory and experiments,” IEEE Transactions on Robotics,
vol. 28, no. 4, pp. 967–973, 2012.
[10] S. Scherer, V. Agrawal, G. Best, C. Cao, K. Cujic, R. Darnley, R. De-
Bortoli, E. Dexheimer, B. Drozd, R. Garg, et al., “Resilient and modular
subterranean exploration with a team of roving and flying robots,” Field
Robotics, vol. 2, pp. 678–734, 2022.
[11] L. Clark, J. Galante, B. Krishnamachari, and K. Psounis, “A queue-
stabilizing framework for networked multi-robot exploration,” IEEE
Robotics and Automation Letters, vol. 6, no. 2, pp. 2091–2098, 2021.
[12] R. Shrestha, F.-P. Tian, W. Feng, P. Tan, and R. Vaughan, “Learned map
prediction for enhanced mobile robot exploration,” in 2019 International
Conference on Robotics and Automation (ICRA).
IEEE, 2019, pp.
1197–1204.
[13] S. K. Ramakrishnan, Z. Al-Halah, and K. Grauman, “Occupancy antici-
pation for efficient exploration and navigation,” in European conference
on computer vision.
Springer, 2020, pp. 400–418.
[14] C. Ho, S. Kim, B. Moon, A. Parandekar, N. Harutyunyan, C. Wang,
K. Sycara, G. Best, and S. Scherer, “Mapex: Indoor structure explo-
ration with probabilistic information gain from global map predictions,”
in 2025 IEEE International Conference on Robotics and Automation
(ICRA).
IEEE, 2025, pp. 13 074–13 080.
[15] K. M. Wurm, C. Stachniss, and W. Burgard, “Coordinated multi-robot
exploration using a segmentation of the environment,” in 2008 IEEE/RSJ
International Conference on Intelligent Robots and Systems.
IEEE,
2008, pp. 1160–1165.
[16] S. Kim, M. Corah, J. Keller, G. Best, and S. Scherer, “Multi-robot
multi-room exploration with geometric cue extraction and circular
decomposition,” IEEE Robotics and Automation Letters, vol. 9, no. 2,
pp. 1190–1197, 2023.
[17] J. Chiun, S. Zhang, Y. Wang, Y. Cao, and G. Sartoretti, “Marvel: Multi-
agent reinforcement learning for constrained field-of-view multi-robot
exploration in large-scale environments,” in 2025 IEEE International
Conference on Robotics and Automation (ICRA).
IEEE, 2025, pp.
11 392–11 398.
[18] M. Corah and N. Michael, “Efficient online multi-robot exploration
via distributed sequential greedy assignment.” in Robotics: Science and
Systems, vol. 13.
Cambridge, MA, 2017.
[19] F. Amigoni, J. Banfi, and N. Basilico, “Multirobot exploration of
communication-restricted environments: A survey,” IEEE Intelligent
Systems, vol. 32, no. 6, pp. 48–57, 2018.
[20] J. De Hoog, S. Cameron, and A. Visser, “Role-based autonomous multi-
robot exploration,” in 2009 Computation World: Future Computing,
Service Computation, Cognitive, Adaptive, Content, Patterns.
IEEE,
2009, pp. 482–487.
[21] N. Goddemeier, K. Daniel, and C. Wietfeld, “Role-based connectivity
management with realistic air-to-ground channels for cooperative uavs,”
IEEE Journal on Selected Areas in Communications, vol. 30, no. 5, pp.
951–963, 2012.
[22] Y. Pei, M. W. Mutka, and N. Xi, “Coordinated multi-robot real-time
exploration with connectivity and bandwidth awareness,” in 2010 IEEE
international conference on robotics and automation.
IEEE, 2010, pp.
5460–5465.
[23] K. Cesare, R. Skeele, S.-H. Yoo, Y. Zhang, and G. Hollinger, “Multi-
uav exploration with limited communication and battery,” in 2015 IEEE
international conference on robotics and automation (ICRA).
IEEE,
2015, pp. 2230–2235.
[24] M. A. Schack, J. G. Rogers, and N. T. Dantam, “The sound of silence:
Exploiting information from the lack of communication,” IEEE Robotics
and Automation Letters, vol. 9, no. 7, pp. 6736–6743, 2024.
[25] G. Georgakis, B. Bucher, A. Arapin, K. Schmeckpeper, N. Matni, and
K. Daniilidis, “Uncertainty-driven planner for exploration and naviga-
tion,” in 2022 International Conference on Robotics and Automation
(ICRA).
IEEE, 2022, pp. 11 295–11 302.
[26] S. Baek, B. Moon, S. Kim, M. Cao, C. Ho, S. Scherer, and J. H.
Jeon, “Pipe planner: Pathwise information gain with map predictions for
indoor robot exploration,” in 2025 IEEE/RSJ International Conference
on Intelligent Robots and Systems (IROS). IEEE, 2025, pp. 7684–7691.
[27] A. J. Hallinan Jr, “A review of the weibull distribution,” Journal of
quality technology, vol. 25, no. 2, pp. 85–93, 1993.
[28] A. Aydemir, P. Jensfelt, and J. Folkesson, “What can we learn from
38,000 rooms? reasoning about unexplored space in indoor environ-
ments,” in 2012 IEEE/RSJ International Conference on Intelligent
Robots and Systems.
IEEE, 2012, pp. 4675–4682.
[29] R. Suvorov, E. Logacheva, A. Mashikhin, A. Remizova, A. Ashukha,
A. Silvestrov, N. Kong, H. Goka, K. Park, and V. Lempitsky,
“Resolution-robust large mask inpainting with fourier convolutions,”
in Proceedings of the IEEE/CVF winter conference on applications of
computer vision, 2022, pp. 2149–2159.
