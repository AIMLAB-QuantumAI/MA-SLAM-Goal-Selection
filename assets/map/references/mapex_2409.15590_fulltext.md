## PDF page 1
MapEx: Indoor Structure Exploration with
Probabilistic Information Gain from Global Map Predictions
Cherie Ho∗1, Seungchan Kim∗1, Brady Moon1, Aditya Parandekar2, Narek Harutyunyan3,
Chen Wang4, Katia Sycara1, Graeme Best5, Sebastian Scherer1
Abstract— Exploration is a critical challenge in robotics,
centered on understanding unknown environments. In this
work, we focus on structured indoor environments, which often
exhibit predictable, repeating patterns. Conventional frontier-
based exploration approaches have difficulty leveraging this
predictability, relying on simple heuristics such as ‘closest
first’ for exploration. More recent deep learning-based methods
predict unknown regions of the map for information gain
computation, but these approaches are often sensitive to the
predicted map quality or fail to account for sensor coverage.
To overcome these issues, our key insight is to jointly reason
over what the robot can observe and its uncertainty to calculate
probabilistic information gain. We introduce MapEx, a new
exploration framework that uses predicted maps to form
probabilistic sensor model for information gain estimation.
MapEx generates multiple predicted maps based on observed
information, and takes into consideration both the computed
variances of predicted maps and estimated visible area to
estimate the information gain of a given viewpoint. Experiments
on the real-world KTH dataset showed on average 12.4%
improvement than representative map-prediction based explo-
ration and 25.4% improvement than nearest frontier approach.
Website: https://mapex-explorer.github.io/
I. INTRODUCTION
Exploration is an important problem in robotics, with
applications ranging from indoor search and rescue oper-
ations [1] to planetary missions [2] and outdoor monitor-
ing [3]. The primary objective of exploration is to plan paths
in an unknown environment to maximize understanding of
the environment within a limited budget. This objective may
involve building an accurate map [4], identifying objects of
interest [5], and finding traversable routes for robot teams [6].
The key challenge in exploration is choosing how to navigate
to maximize information gain, which requires reasoning over
unobserved space due to uncertain environment geometry,
occlusions, sensor range limits, and sensor noise.
Many real-world environments possess inherent structure,
predictability, and repeatability of environment geometry. For
example, indoor environments such as offices or hospitals
consist of repeated rooms and corridors, where observing
partial views of the space can provide valuable informa-
tion for predicting the overall layout. However, most exist-
ing approaches have difficulty leveraging this predictability
* Equal Contributions
This work was supported by the NSF Graduate Research Fellowship
under Grant No. DGE1745016, ARL award W911NF2320007, AIST project
OSP00011981, and CMU GSA/Provost Conference Funding.
1 Carnegie Mellon University Robotics Institute
2 BITS, Pilani – Goa
3 Brown University
4 University at Buffalo
5 University of Technology, Sydney
Corresponding Authors: {cherieh,seungch2}@andrew.cmu.edu
Fig. 1.
We present MapEx, a new framework that uses predicted maps for
indoor exploration. Our key insight is to calculate probabilistic information
gain that jointly reasons on coverage and uncertainty. We validate with a
real-world floor plan dataset and show superior exploration performance
compared to related map-prediction based exploration algorithms.
for more efficient exploration. For instance, conventional
frontier-based exploration [7], [8] do not directly reason over
the predictable nature of the environment. Instead, they rely
on heuristics such as “visit closest area first”.
To leverage such structural predictability, recent work
has explored using deep learning techniques to predict un-
known regions of maps, and use such prediction to improve
exploration. For instance, IG-Hector [9] uses a predicted
map to estimate how much area can be observed from
a viewpoint. However, such viewpoint scoring heuristic is
sensitive to the accuracy of the predicted map. UPEN [10]
instead leverages such uncertain map prediction behavior, by
explicitly predicting map uncertainty and then going towards
these areas. However, this method does not consider sensor
coverage or visibility, which do not reflect actual sensor
acquisition. Therefore, our key insight is to jointly reason
over what the robot can observe and its uncertainty to form
probabilistic information gain from multiple predicted maps.
We propose MapEx, a novel exploration framework that
uses predicted maps to form probabilistic sensor model as
information gain metric. MapEx generates multiple predicted
arXiv:2409.15590v3  [cs.RO]  16 Jul 2025


## PDF page 2
maps from the observed information, from which we com-
pute mean and variance maps. We take the variances of
predicted maps and estimated visible area into consideration
to compute the information gain of a given viewpoint for
exploration planning. We tested MapEx with the real-world
KTH floor plan dataset [11], demonstrating superior explo-
ration performance and topological understanding by 12.4%
to SOTA predicted-map based exploration methods and by
25.4% to nearest-frontier method.
In summary, our contributions are as follows:
• We present a new robot exploration framework that uses
predicted maps to form probabilistic sensor model as
information gain metric for exploration planning.
• We use the information gain metric to augment frontier-
based exploration, which achieves improved exploration
results on the real-world KTH floor plan dataset [11]
over SOTA methods that uses map predictions (IG-
Hector [9], UPEN [10]).
• Finally, we show the predicted maps produced by
MapEx have improved global topological understanding
and higher utility for downstream path planning.
II. RELATED WORK
A. Robot Exploration
Exploring an unknown environment, or finding paths to
build a map, are core challenges in robotics research. Tra-
ditional robotic exploration approaches use the concept of
frontiers [7], the boundaries between known and unknown
space. Robots greedily select the next frontiers to visit,
by using distance-based measures [7] or variants such as
viewpoint selection and graph-search heuristics [12]. Another
category of popular approaches uses information theory;
these approaches [13], [14] seek to maximize the informa-
tion gain over the next actions. Other approaches include
topological [15] and graph-based [16] approaches that model
topological representations of the environment and build
graphs that are scalable to large environments.
B. Image Inpainting
Image inpainting is a widely-researched topic in Computer
Vision that focuses on reconstructing missing parts of an
image [17], [18]. Recently, with the advent of deep learn-
ing, many image inpainting works proposed methods that
leverage various architectures such as convolutional neural
network [19], encoder-decoder [20]. More recently, image
inpainting is extensively used in robot applications to predict
maps, such as completing semantic segmentation map [21],
[22] and reconstructing offroad terrain map [23]–[25]. In this
work, we use LaMa [26], a large-mask image inpainting
network, to fill in unseen regions and complete a global
predicted map given the observation.
C. Map Prediction for Exploration
To leverage structural predictability, there is a body of
work on image inpainting techniques to predict unobserved
areas of a map for exploration [9], [10], [27]–[35]. The field
is summarized in a survey paper [36]. We find work that
uses Hough line features of observed maps to predict maps
by searching for most similar pre-built maps in a dataset
[28]. However, the perception input and output may not be
expressive enough for maps with more complex geometry.
Deep learning emerges as a promising approach for map
prediction as the models and outputs are more expressive.
Several works leverage deep learning-based map predictors
with deep reinforcement learning-based planners for explo-
ration [29]–[31]. However, these approaches are limited to
short horizon decisions, such as 2.5m away from the robot
[29], one step towards a direction [30], [31].
Our work builds on successful approaches that leverage
deep-learning map prediction techniques and couple them
with classical exploration planning techniques that allows
more explicit planning over longer horizons, and no need for
data to learn planning [9], [10], [28], [32], [37]. One method
to using the prediction for exploration is to estimate the
potential new information from a predicted sensor coverage
at a given viewpoint and use it as an information gain
metric [9], [28], [32], [37]. However, this information gain
metric is susceptible to poor map predictions. Alternatively,
UPEN [10] leverages such uncertainty in map prediction,
to bias exploration towards high-uncertainty areas. UPEN
estimates map uncertainty by predicting an ensemble of
maps and using its variance as uncertainty. However, the
information metric used is purely variance over the path
and does not consider the potential sensor coverage, which
is important to encapsulate actual information gain. To
address the limitations of past work, MapEx jointly reasons
over the predicted sensor coverage and the uncertainty of
map prediction to form probabilistic information gain that
is easily used by classical exploration frameworks [7], to
generate long-horizon and informative exploration paths.
III. PROBLEM STATEMENT
We address the problem of robot exploration in unknown
indoor environments to gain a comprehensive understanding
of the structure. Consider a robot exploring a 2D environment
E ⊂R2. The robot’s state is represented as a 2D discrete
state x = [x, y], and the robot’s action a ∈A transitions its
pose on a diagonally-connected grid at each timestep. The
robot is equipped with a 2D LiDAR sensor with range λ.
At time t = 0, the robot starts with no prior knowledge
of the environment, and at each timestep t, it receives 2D
LiDAR measurements ot from evenly spaced rays spanning
360◦originating from the robot state xt, and takes an action
at according to the planner. We assume that the robot’s pose
in a global coordinate frame is known and noise-free LiDAR
range measurements are available. It continues to take actions
and receive measurements until the time budget T.
The robot updates a 2D occupancy grid Ot from a top-
down view (or observed map), which represents the accu-
mulation of LiDAR observations o{1:t} up until time t. An
observed map Ot has three labels (0: free, 0.5: unknown, 1:
occupied). Along with this, the robot generates 2D predicted
map Pt from Ot using a global prediction module; we will
explain the details of the global map prediction in Sec. IV.


## PDF page 3
Fig. 2.
MapEx Framework: MapEx estimates probabilistic information gain from predicted maps to use in a frontier explorer. A robot accumulates
observations into a top-down occupancy map, which is passed to an ensemble of map predictors to generate multiple map predictions. Information gain for
each frontier is then estimated based on the mean and variance of the predicted maps. Finally, the frontier with the highest reward is set as the next goal.
Fig. 3.
Example Map Prediction: Given the observed map, our model
predictor can generate a reasonable predicted map that is close to the ground-
truth map. These predictions are used in MapEx for viewpoint scoring.
We aim to plan an exploration path trajectory, or a se-
quence of states {x0, x1...}, which maximizes understanding
of the environment. This can be measured in many different
ways, ranging from pixel-wise accuracy to topological use-
fulness of Ot and Pt; we define several relevant metrics to
validate our experiments later in Sec. V.
IV. APPROACH
To efficiently explore structured indoor environments, we
leverage predicted maps to identify areas with high proba-
bilistic information gain. The MapEx pipeline, illustrated in
Fig. 2, consists of four key steps:
1) Predicting maps Pt from observed map Ot (Sec. IV-A);
2) Quantifying map prediction uncertainty (Sec. IV-B);
3) Estimating probabilistic information gain (Sec. IV-C);
4) Using information gain for exploration (Sec. IV-D).
A. Global Map Prediction
While LiDAR provides an accurate occupancy map Ot in
observed areas, large areas in the environment often remain
unobserved due to sensor range and occlusions, especially in
indoor settings. Therefore, we use a global map prediction
module G, which predicts unknown regions and produces a
complete predicted map Pt as
Pt = G(Ot).
(1)
Given the prevalence of large unknown areas during indoor
exploration, we use LaMa network architecture [26], which
has large receptive field and the ability to understand global
context, making it suitable for inpainting maps with large
unknown areas. We treat a top-down view occupancy grid
as a 2D image (where 1 pixel = 0.1m) and regard the
unknown areas of the environment similarly to missing parts
of an image. LaMa is used to predict what lies beyond the
robot’s observation. To increase map prediction performance,
we fine-tuned LaMa’s out-of-the-box Places2 weights using
the KTH floor plan dataset [11]. Our training set consists
of (observed map, ground truth map) data pairs collected
through nearest-frontier exploration. Unlike prior works that
predicts local maps [9], [10], we generate global predicted
maps to enable more comprehensive global planning in
exploration. Fig. 3 shows an example of an observed map,
associated predicted map and ground-truth map.
B. Uncertainty Estimation and Variance Map
While the robot can reasonably predict the map Pt given
the observed map Ot, there is inherent ambiguity in the
unobserved areas. Therefore, the robot should estimate the
uncertainty of the predictions. To achieve this, we maintain
an ensemble of separate LaMa networks Gi, and let each Gi
generate a prediction:
Pi,t = Gi(Ot).
(2)
We used the entire training set to fine-tune G, and split
the training set into np subsets, each used to fine-tune the
parameters of Gi. This allows np independent predictions Pi,t
given the same observed map Ot. Using these predictions,
we can generate a pixel-wise variance map Vt:
Vt = Variance(Pi,t),
i ∈{1, 2, . . . np}.
(3)
In this work, we set prediction ensemble size np = 3.
C. Calculating Probabilistic Information Gain
To explore an unknown environment effectively, it’s cru-
cial for the robot to move towards areas where it can gain the
most information. This requires identifying viewpoints where
the sensor coverage is high, as these locations provide the
greatest potential for uncovering new areas, and also areas
with high uncertainty. Accurate estimation of information
gain is essential as poor estimates can lead to inefficient
exploration. We detail how we derive probabilistic infor-
mation gain using the predicted and variance maps defined
in Sec. IV-A and IV-B. To estimate sensor visibility given
uncertain predictions, relying on deterministic raycasting, as
done in [28], [37], can lead to inaccurate results when the
predicted maps are unreliable. To address this, we instead


## PDF page 4
Fig. 4. Illustration of different raycast methods: By raycasting only with
an observed map, the robot may overestimate the potential information gain.
Using a deterministic raycast may lead to incorrect gain estimates when map
predictions are not correct. In contrast, MapEx uses a probabilistic raycast
to reason on potential sensor coverage, resulting in improved exploration.
employ a probabilistic variant of raycasting. Fig. 4 illustrates
the difference between raycast methods.
Given a viewpoint c ∈E, we generate nl hypothetical rays
Rj (where j = 1, 2, . . . , nl) with a range of λ, emitted in
a 360◦pattern originating from c. In a deterministic raycast
approach, each ray Rj stops when it hits an occupied cell,
and if there are no obstructing cells along its path, Rj
reach the end at a distance of λ. In this work, we use a
probabilistic raycast approach instead: first, we calculate the
mean predicted map Pt, which is the average of predicted
maps {Pi,t}. Each ray Rj starts with an initial accumulated
occupancy value ∆= 0, and as Rj passes through the pixels
of Pt, it adds the occupancy value of each pixel in the mean
map Pt to ∆. When ∆reaches a threshold ϵ, the raycast
terminates. Given ray end points, we perform a flood fill to
generate a sensor coverage mask. We then mask out already
observed areas from the sensor coverage mask to generate
a visibility mask ν, which probabilistically represents the
unknown area estimated to be visible at location c. We
then compute information gain I by summing the values of
all pixels in the variance map Vt that also fall within the
visibility mask ν. In other words,
I =
X
(xk,yk)
Vt[xk, yk],
∀(xk, yk) ∈ν.
(4)
This information gain I estimates the potential reduction in
uncertainty, not just by considering the size of observable
area, but also the variance it will cover. Through empirical
testing, we found that ϵ = 0.8 yields the best performance.
D. MapEx: Map Exploration with Prediction
Here, we explain how the MapEx algorithm is structured
and uses the information gain values to augment a frontier-
based explorer for efficient exploration. When selecting the
next frontier, the robot first generates a predicted map Pt
based on the current observed occupancy grid Ot. Addition-
ally, it generates an ensemble of predictions {Pi,t}, from
which it computes the variance map Vt. The frontiers are ex-
tracted from the boundary between known and unknown cells
in Ot, similar in [7]. We cluster frontiers using connected
components, filter out small ones, and use the centroids of
the remaining clusters as final frontiers. When calculating the
Algorithm 1 MapEx Exploration Planner
Input: environment E, time budget T, start pose x0
1: for t in T:
2:
observation ot ←xt, update occupancy grid Ot
3:
if waypoint Ψ is not available:
4:
prediction Pt ←G(Ot), Pi,t ←Gi(Ot)
▷Eq. 1, 2
5:
variance map Vt ←Pi,t
▷Eq. 3
6:
extract frontiers F ←Ot
7:
for frontier f in F:
8:
visibility mask ν ←probabilistic raycast(f, Pi,t)
9:
info gain I ←P
(xk,yk)∈ν Vt(xk, yk)
▷Eq. 4
10:
score frontier f.score ←I/||xt −f||2
11:
waypoint Ψ ←choose frontier with maximum score
12:
at ←local planner(Ψ), transitions to xt+1
Output: Observed map OT , predicted map PT
score for these frontiers, the information gain is measured
as described in Sec. IV-C. To discourage backtracking, we
divide each frontier score by the Euclidean distance from the
current pose of the robot to each frontier, so that if the scores
are similar, the robot prefers to select a closer frontier. Once
the waypoint is chosen, a local path is generated using an
A* local planner, and the robot moves along the path. The
pseudocode of the algorithm is provided in Alg. 1.
V. EXPERIMENTS
We evaluate MapEx in a simulator using real-world floor
plan datasets, comparing its performance against state-of-the-
art baselines and conducting ablation studies.
A. Real-world Floor Plan Dataset
To benchmark real-world performance, we use the KTH
floor plan dataset [11], which after removing repeated maps,
contains 149 campus floor plan blueprints described as XML
files of wall and door locations for each room. We adapt
the processing code from [38] to obtain the occupancy map
and manually correct inaccuracies in the processed map. We
then downsample the map to 0.1m per pixel. For training the
map predictor and then testing the navigation, we split the
floor plans into an 80:20 train-test split. We take care not
to include floor plans from the same building into both the
train and test set, to test the generalizability of our method.
B. Experimental Setup
All methods were tested on 10 held-out floor plans in the
KTH dataset, over 1000 timesteps. The robot starts at the 4
corners of each floor plan, resulting in a total of 40 {floor
plan, start pose} initial conditions. The robot is equipped
with a LiDAR with a range of 20m and 2500 samples per
scan. For the map predictor, we fine-tuned with 2367 images
in the training set, with a batch size of 4 for 40 epochs.
C. Baselines
We select three baselines for comparison, from which one
is a classical frontier-based approach and two are represen-
tative map prediction-based exploration methods.


## PDF page 5
Fig. 5.
Exploration Progress over Time: MapEx explores the map best resulting in the most accurate predicted map. In contrast, UPEN [10] which
optimizes for high variance without sensor coverage, searches a limited amount of area. IG-Hector [9] only considers sensor coverage and therefore we
hypothesize it does not explore sufficiently at the start due to inadequate map predictions.
• Nearest-Frontier [7]: A classical exploration approach
that visits frontiers with lowest euclidean distance.
• IG-Hector [9]: Map-prediction based approach that uses
the predicted map to estimate a viewpoint’s sensor
coverage and use it as information gain metric.
• UPEN [10]: Map-prediction based approach that uses an
ensemble of map predictions to estimate map prediction
uncertainty that is used as exploration heuristic.
We also ablate the impact of different components of the
information gain metric used by MapEx, to quantify the
relative impact. For all ablation methods, we kept the frontier
exploration framework the same, with only the frontier
scoring method different. Specifically, we investigate
• Deterministic - Using deterministic raycast, instead of
probabilistic raycast, on the predicted map.
• No Variance - Summing number of pixels, instead of
variance, in visibility mask, on the predicted map.
• Observed Map - Using observed map for raycast. As
there is no predicted maps to produce variance, we sum
number of pixels in the visibility mask.
• No Visibility - No raycast performed. We sum the
variance within 5m of the viewpoint.
D. Metrics
We evaluate MapEx using a variety of metrics to compre-
hensively evaluate the information gained by the robot: cov-
erage, predicted map quality, and topological understanding.
Coverage: Percentage of the map observed by the robot.
Predicted Map Quality: The intersection over union (IoU)
of the predicted 2D occupancy map and the ground truth
occupancy map. Specifically, we use the IoU of the occupied
class within the building footprint. A higher IoU indicates a
more accurate predicted map.
Topological Understanding: We propose a new metric,
Topological Understanding (TU), to directly evaluate how
much the outcome of a robot’s exploration aids downstream
path planning tasks. The TU metric is defined as follows:
given the exploration result up to timestep t, represented by
Fig. 6.
Examples of MapEx frontier scoring:
We show examples of
selected frontiers compared to a lower value frontier, to show the use of
jointly reasoning on sensor coverage and uncertainty to guide exploration.
the predicted map Pt, we use it to plan an A* path from
a start point to a goal. A path is considered successful if it
reaches the goal. A path is considered a failure if it collides
with an occupied cell in the ground truth map or fails to
reach the goal. We measure success rates for 100 random
goal locations per map across different methods.
E. Comparison to Baseline Exploration Methods
1) Qualitative Analysis: Fig. 5 compares the exploration
progress over time for a test map using different methods.
UPEN [10] reasons on variance at the path and does not
consider sensor coverage, likely leading it to explore areas
with high variance near the center of the map. In contrast,


## PDF page 6
Fig. 7.
MapEx outperforms map prediction-based and nearest exploration
planners in terms of Coverage, IoU and Topological Understanding metrics.
at t = 500, MapEx also explores the center, but quickly
shifts to a more informative hallway, estimating high sensor
coverage. IG-Hector [9], which focuses on sensor coverage,
struggles early likely due to poor map predictions, causing
inefficient exploration of tight spaces. In comparison, as
seen in t = 200, MapEx searches a relatively open area,
gathering information about surrounding rooms. Overall,
MapEx explores more informative regions within the same
timeframe, resulting in a higher-quality predicted map com-
pared to the baselines. Fig. 6 provides additional quali-
tative examples of MapEx’s frontier scoring, showcasing
the advantage of jointly reasoning on sensor coverage and
uncertainty. Fig. 6a,b show top-scoring frontiers with high
sensor coverage with medium uncertainty. In contrast, Fig.
6c presents a case where MapEx selects a frontier that covers
smaller area but has high uncertainty, rather than one with
higher coverage but less potential for learning, highlighting
the importance of uncertainty-aware exploration.
2) Quantitative Analysis: We compare MapEx’s explo-
ration performance against the baselines in terms of coverage
and predicted IoU. As shown in Fig. 7, MapEx achieves
the best performance. The area under the curves show
MapEx outperforms Nearest by 33.3% in coverage and by
22.9% in IoU, while improving on UPEN [10] by 16.2%
in coverage and 9.9% in IoU, and on IG-Hector [9] by
15.5% in coverage and 12.3% in IoU. Nearest focuses on
close frontiers, resulting in low coverage and IoU. UPEN
initially shows steep gains by optimizing for high variance
areas, but plateaus as it visits areas of low information
gain. IG-Hector prioritizes high sensor coverage but struggles
early likely due to poor map prediction. In contrast, MapEx
reasons about both sensor coverage and uncertainty, yielding
superior results throughout. We further compare MapEx with
baselines using Topological Understanding (TU) metric to
quantify the utility of the produced predicted maps (Fig. 7).
MapEx surpasses Nearest by 20.1%, UPEN by 9.6%, and IG-
Hector by 11.1%. Across all metrics, MapEx demonstrates
25.4% better performance than Nearest, and 12.4% better
than map-prediction based exploration baselines.
Fig. 8.
Ablation comparisons of MapEx in terms of Coverage, IoU and
Topological Understanding metrics.
F. Ablation Studies
Next, we ablate the inclusion of different components of
the information gain metric used by MapEx to quantify the
relative impact. Fig. 8 compares the coverage, predicted IoU,
and topological understanding. We find reasoning on sensor
coverage to be critical, as No Visibility, which does not
use visibility mask and only sums variance in nearby areas,
shows poor exploration. Both No Variance and Deterministic
show superior performance by considering sensor coverage.
Interestingly, Observed Map, which reasons on observed
map, shows competitive performance. This demonstrates the
need for a good information gain metric when leveraging
predicted maps. By jointly reasoning on sensor coverage
and uncertainty, the full MapEx exhibits superior exploration
performance and produces higher-utility predicted maps.
VI. CONCLUSION
In this work, we proposed MapEx, a novel framework for
exploration planning in indoor environments with structural
predictability. The core of our approach is a probabilistic
information gain metric, calculated from multiple predicted
maps, which enables the exploration planner to jointly reason
about sensor coverage and uncertainty of a given viewpoint.
The metric is integrated into a frontier-based exploration
framework as a frontier score. Extensive experiments on a
real-world floor plan dataset demonstrate that MapEx signifi-
cantly improves exploration performance compared to related
map prediction-based algorithms, validating the utility of our
frontier scoring method. Finally, we show that the explored
maps exhibit superior topological understanding, making
them more useful for downstream path planning tasks. For
future work, we are interested in extending to multi-robot ex-
ploration [39] and exploring usage of reinforcement learning
in a frontier framework [40] for improved performance.
VII. ACKNOWLEDGEMENT
We thank Siddarth Narasimhan for sharing a more pro-
cessed KTH dataset and providing valuable insights into
baseline reproduction. We additionally thank Simon Stepput-
tis, Yaqi Xie, John Keller, David Fan and Mononito Goswami
for helpful discussions.


## PDF page 7
REFERENCES
[1] C. Sampedro, A. Rodriguez-Ramos, H. Bavle, A. Carrio, P. de la
Puente, and P. Campoy, “A fully-autonomous aerial robot for search
and rescue applications in indoor environments using learning-based
techniques,” Journal of Intelligent & Robotic Systems, vol. 95,
pp. 601–627, 2019.
[2] K. Schilling and C. Jungius, “Mobile robots for planetary exploration,”
Control Engineering Practice, vol. 4, no. 4, pp. 513–524, 1996.
[3] G. Hitz, A. Gotovos, M.-´E. Garneau, C. Pradalier, A. Krause, R. Y.
Siegwart, et al., “Fully autonomous focused exploration for robotic
environmental monitoring,” in Proc. of IEEE International Conference
on Robotics and Automation (ICRA), pp. 2658–2664, 2014.
[4] B. Yamauchi, A. Schultz, and W. Adams, “Mobile robot exploration
and map-building with continuous localization,” in Proc. of IEEE
International Conference on Robotics and Automation (ICRA), vol. 4,
pp. 3715–3720, 1998.
[5] D. S. Chaplot, D. P. Gandhi, A. Gupta, and R. R. Salakhutdinov,
“Object goal navigation using goal-oriented semantic exploration,” Ad-
vances in Neural Information Processing Systems, vol. 33, pp. 4247–
4258, 2020.
[6] S. Zhang, X. Zhang, T. Li, J. Yuan, and Y. Fang, “Fast active
aerial exploration for traversable path finding of ground robots in
unknown environments,” IEEE Transactions on Instrumentation and
Measurement, vol. 71, pp. 1–13, 2022.
[7] B. Yamauchi, “A frontier-based approach for autonomous exploration,”
in Proc. of IEEE International Symposium on Computational Intelli-
gence in Robotics and Automation (CIRA), pp. 146–151, 1997.
[8] G. Best, R. Garg, J. Keller, G. A. Hollinger, and S. Scherer, “Multi-
robot, multi-sensor exploration of multifarious environments with
full mission aerial autonomy,” The International Journal of Robotics
Research, vol. 43, no. 4, pp. 485––512, 2024.
[9] R. Shrestha, F.-P. Tian, W. Feng, P. Tan, and R. Vaughan, “Learned
map prediction for enhanced mobile robot exploration,” in Proc.
of International Conference on Robotics and Automation (ICRA),
pp. 1197–1204, 2019.
[10] G. Georgakis, B. Bucher, A. Arapin, K. Schmeckpeper, N. Matni,
and K. Daniilidis, “Uncertainty-driven planner for exploration and
navigation,” in IEEE Conference on Robotics and Automation (ICRA),
2022.
[11] A. Aydemir, P. Jensfelt, and J. Folkesson, “What can we learn
from 38,000 rooms? Reasoning about unexplored space in indoor
environments,” in Proc. of IEEE/RSJ International Conference on
Intelligent Robots and Systems (IROS), pp. 4675–4682, 2012.
[12] G. Best, R. Garg, J. Keller, G. A. Hollinger, and S. Scherer, “Resilient
multi-sensor exploration of multifarious environments with a team of
aerial robots,” in Proceedings of Robotics: Science and Systems, 2022.
[13] F. Bourgault, A. A. Makarenko, S. B. Williams, B. Grocholsky, and
H. F. Durrant-Whyte, “Information based adaptive robotic explo-
ration,” in Proc. of IEEE/RSJ International Conference on Intelligent
Robots and Systems (IROS), vol. 1, pp. 540–545, 2002.
[14] S. Bai, J. Wang, F. Chen, and B. Englot, “Information-theoretic explo-
ration with Bayesian optimization,” in Proc. of IEEE/RSJ International
Conference on Intelligent Robots and Systems (IROS), 2016.
[15] S. Kim, S. Bhattacharya, R. Ghrist, and V. Kumar, “Topological
exploration of unknown and partially known environments,” in Proc. of
IEEE/RSJ International Conference on Intelligent Robots and Systems
(IROS), pp. 3851–3858, 2013.
[16] C. Cao, H. Zhu, H. Choset, and J. Zhang, “TARE: A hierarchical
framework for efficiently exploring complex 3D environments.,” in
Proc. of Robotics: Science and Systems, vol. 5, 2021.
[17] M. Bertalmio, L. Vese, G. Sapiro, and S. Osher, “Simultaneous
structure and texture image inpainting,” IEEE Transactions on Image
Processing, vol. 12, no. 8, pp. 882–889, 2003.
[18] J. Hays and A. A. Efros, “Scene completion using millions of
photographs,” ACM Transactions on Graphics (ToG), vol. 26, no. 3,
pp. 4–es, 2007.
[19] G. Liu, F. A. Reda, K. J. Shih, T.-C. Wang, A. Tao, and B. Catanzaro,
“Image inpainting for irregular holes using partial convolutions,” in
Proc. of European Conference on Computer Vision (ECCV), pp. 85–
100, 2018.
[20] D. Pathak, P. Krahenbuhl, J. Donahue, T. Darrell, and A. A. Efros,
“Context encoders: Feature learning by inpainting,” in Proc. of IEEE
Conference on Computer Vision and Pattern Recognition, 2016.
[21] Y. Song, C. Yang, Y. Shen, P. Wang, Q. Huang, and C. J. Kuo,
“Spg-net: Segmentation prediction and guidance network for image
inpainting,” in British Machine Vision Conference 2018, BMVC 2018,
Newcastle, UK, September 3-6, 2018, p. 97, BMVA Press, 2018.
[22] C. Ho, J. Zou, O. Alama, S. M. J. Kumar, B. Chiang, T. Gupta,
C. Wang, N. Keetha, K. Sycara, and S. Scherer, “Map it anywhere
(mia): Empowering bird’s eye view mapping using large-scale public
data,” in Advances in Neural Information Processing Systems, 2024.
[23] M. St¨olzle, T. Miki, L. Gerdes, M. Azkarate, and M. Hutter, “Re-
constructing occluded elevation information in terrain maps with self-
supervised learning,” IEEE Robotics and Automation Letters, vol. 7,
no. 2, pp. 1697–1704, 2022.
[24] S. Triest, D. D. Fan, S. Scherer, and A.-A. Agha-Mohammadi,
“Unrealnet: Learning uncertainty-aware navigation features from high-
fidelity scans of real environments,” in 2024 IEEE International
Conference on Robotics and Automation (ICRA), 2024.
[25] S. Aich, W. Wang, P. Maheshwari, M. Sivaprakasam, S. Triest, C. Ho,
J. M. Gregory, J. G. R. I. au2, and S. Scherer, “Deep bayesian future
fusion for self-supervised, high-resolution, off-road mapping,” 2024.
[26] R. Suvorov, E. Logacheva, A. Mashikhin, A. Remizova, A. Ashukha,
A. Silvestrov, N. Kong, H. Goka, K. Park, and V. Lempitsky,
“Resolution-robust large mask inpainting with Fourier convolutions,”
in Proc. of IEEE/CVF Winter Conference on Applications of Computer
Vision, pp. 2149–2159, 2022.
[27] H. J. Chang, C. S. G. Lee, Y.-H. Lu, and Y. C. Hu, “P-slam:
Simultaneous localization and mapping with environmental-structure
prediction,” IEEE Transactions on Robotics, vol. 23, no. 2, pp. 281–
293, 2007.
[28] M. Luperto and F. Amigoni, “Reconstruction and prediction of the
layout of indoor environments from two-dimensional metric maps,”
Engineering Applications of Artificial Intelligence, 2022.
[29] S. K. Ramakrishnan, Z. Al-Halah, and K. Grauman, “Occupancy
anticipation for efficient exploration and navigation,” in Proc. of
European Conference on Computer Vision (ECCV), 2020.
[30] Y. Tao, E. Iceland, B. Li, E. Zwecher, U. Heinemann, A. Cohen,
A. Avni, O. Gal, A. Barel, and V. Kumar, “Learning to explore
indoor environments using autonomous micro aerial vehicles,” in 2024
IEEE International Conference on Robotics and Automation (ICRA),
pp. 15758–15764, 2024.
[31] E. Zwecher, E. Iceland, S. R. Levy, S. Y. Hayoun, O. Gal, and A. Barel,
“Integrating deep reinforcement and supervised learning to expedite
indoor mapping,” in 2022 International Conference on Robotics and
Automation (ICRA), pp. 10542–10548, 2022.
[32] L. Ericson and P. Jensfelt, “Beyond the frontier: Predicting unseen
walls from occupancy grids by learning from floor plans,” IEEE
Robotics and Automation Letters, vol. 9, no. 8, pp. 6832–6839, 2024.
[33] M. Saroya, G. Best, and G. A. Hollinger, “Online exploration of
tunnel networks leveraging topological CNN-based world predictions,”
in Proc. of IEEE/RSJ International Conference on Intelligent Robots
and Systems (IROS), pp. 6038–6045, 2020.
[34] V. D. Sharma, A. Singh, and P. Tokekar, “Pre-trained masked image
model for mobile robot navigation,” in IEEE International Conference
on Robotics and Automation, ICRA 2024, Yokohama, Japan, May 13-
17, 2024, pp. 5126–5133, IEEE, 2024.
[35] A. H. Tan, S. Narasimhan, and G. Nejat, “4cnet: A diffusion approach
to map prediction for decentralized multi-robot exploration,” arXiv
preprint arXiv:2402.17904, 2024.
[36] A. H. Tan and G. Nejat, “Enhancing robot task completion through
environment and task inference: A survey from the mobile robot
perspective,” Journal of Intelligent & Robotic Systems, vol. 106, 2022.
[37] M. Luperto, L. Fochetta, and F. Amigoni, “Exploration of indoor
environments through predicting the layout of partially observed
rooms,” in Proceedings of the 20th International Conference on
Autonomous Agents and MultiAgent Systems, AAMAS ’21, (Richland,
SC), p. 836–843, International Foundation for Autonomous Agents and
Multiagent Systems, 2021.
[38] J. A. Caley, N. R. Lawrance, and G. A. Hollinger, “Deep learning
of structured environments for robot search,” in Proc. of IEEE/RSJ
International Conference on Intelligent Robots and Systems (IROS),
pp. 3987–3992, 2016.
[39] S. Kim, M. Corah, J. Keller, G. Best, and S. Scherer, “Multi-robot
multi-room exploration with geometric cue extraction and circular
decomposition,” IEEE Robotics and Automation Letters, vol. 9, no. 2,
pp. 1190–1197, 2024.
[40] Y. Hu, J. Geng, C. Wang, J. Keller, and S. Scherer, “Off-policy
evaluation with online adaptation for robot exploration in challenging
environments,” IEEE Robotics and Automation Letters, vol. 8, no. 6,
pp. 3780–3787, 2023.
