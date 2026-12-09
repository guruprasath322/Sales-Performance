# MongoDB Associate Developer Learning Notes

I created these notes after completing the MongoDB Associate Developer exam. The examples use one student records dataset so you can see how CRUD, aggregation, and indexes work together.

| Section | What you’ll practice |
| --- | --- |
| [Quick start](#quick-start) | Set up the database and seed four sample records |
| [CRUD lab](#crud-lab) | Insert, filter, update, and delete documents |
| [Aggregation lab](#aggregation-lab) | Calculate the average score for each course |
| [Index lab](#index-lab) | Compare a query plan before and after creating an index |
| [Practice questions](#practice-questions) | Check your understanding with six original questions |
| [Java project idea](#java-project-idea) | Turn the lab into a command-line application |

## Quick start

Connect to a local MongoDB instance or an Atlas deployment with `mongosh`. Run the blocks in order. Seed the records once in a fresh practice database.

```javascript
use mongodb_associate_lab
```

```javascript
db.students.insertMany([
  { _id: 101, name: "Anu", course: "AIML", score: 85 },
  { _id: 102, name: "Ravi", course: "AIML", score: 72 },
  { _id: 103, name: "Meena", course: "CSE", score: 91 },
  { _id: 104, name: "Kavin", course: "CSE", score: 78 }
]);
```

`students` is the collection. Each student is a document with a unique `_id`.

## CRUD lab

### Create a temporary record

```javascript
db.students.insertOne({ _id: 105, name: "Priya", course: "AIML", score: 68 });
```

### Read with a filter and a projection

Find AIML students who scored at least 75. The filter selects documents, and the projection selects the fields to display.

```javascript
db.students.find(
  { course: "AIML", score: { $gte: 75 } },
  { _id: 0, name: 1, score: 1 }
).sort({ score: -1, _id: 1 });
```

Expected result: `Anu` with a score of `85`.

### Update Ravi’s score

```javascript
db.students.updateOne({ _id: 102 }, { $set: { score: 80 } });
```

Run the read query again. It now returns Anu (85) followed by Ravi (80).

### Delete the temporary record

```javascript
db.students.deleteOne({ _id: 105 });
db.students.countDocuments({});
```

`deletedCount` is `1` on the first run, and four student documents remain.

## Aggregation lab

Count students per course and calculate their average score after the CRUD lab. `$match` selects the input documents, `$group` computes the totals and averages, and `$sort` orders the course summaries.

```javascript
db.students.aggregate([
  { $match: { course: { $in: ["AIML", "CSE"] } } },
  {
    $group: {
      _id: "$course",
      studentCount: { $sum: 1 },
      averageScore: { $avg: "$score" }
    }
  },
  { $sort: { averageScore: -1, _id: 1 } }
]);
```

| Course (`_id`) | Student count | Average score |
| --- | ---: | ---: |
| CSE | 2 | 84.5 |
| AIML | 2 | 82.5 |

## Index lab

Use `explain("executionStats")` to inspect the query before and after creating an index.

```javascript
const aimlFilter = { course: "AIML", score: { $gte: 75 } };

db.students.find(aimlFilter).explain("executionStats");
db.students.createIndex({ course: 1, score: -1 });
db.students.find(aimlFilter).explain("executionStats");
```

The compound index starts with `course`, which the query matches by equality, followed by `score`, which the query filters by range. Compare the winning plan, `totalDocsExamined`, and `totalKeysExamined`. With four documents, focus on how the plan accesses the data. MongoDB may still choose a collection scan for a small dataset.

## Practice questions

1. **How do you find all students who scored at least 80 and display only their names and scores?**

   <details>
   <summary>Show answer</summary>

   ```javascript
   db.students.find(
     { score: { $gte: 80 } },
     { _id: 0, name: 1, score: 1 }
   ).sort({ score: -1, _id: 1 });
   ```

   After the CRUD lab, the result is Meena (91), Anu (85), and Ravi (80). The `$gte` operator includes 80.

   </details>

2. **Why does the projection specify `_id: 0`?**

   <details>
   <summary>Show answer</summary>

   MongoDB includes `_id` by default in an inclusion projection. Setting `_id: 0` removes it from the returned documents.

   </details>

3. **Which method would you use to change the score for one student identified by `_id`?**

   <details>
   <summary>Show answer</summary>

   Use `updateOne()` with a filter on `_id` and `$set` for the score. The update changes the score and preserves the other fields.

   </details>

4. **How would you calculate course averages using only students who scored 80 or higher?**

   <details>
   <summary>Show answer</summary>

   Add `score: { $gte: 80 }` to the first `$match` stage alongside the existing course filter. After the CRUD lab, CSE averages 91 from one student and AIML averages 82.5 from two students.

   </details>

5. **What is the difference between `matchedCount` and `modifiedCount`?**

   <details>
   <summary>Show answer</summary>

   `matchedCount` counts documents matched by the update. `modifiedCount` counts documents whose values changed. Run Ravi’s update twice to see a matched count of `1` and a modified count of `0` on the second run.

   </details>

6. **How can you tell whether MongoDB chose to use the compound index?**

   <details>
   <summary>Show answer</summary>

   Inspect the winning plan from `explain("executionStats")` for an index scan (`IXSCAN`) that names `course_1_score_-1`.

   </details>

## Java project idea

Build a **Student Records CLI** with the MongoDB Java driver. Use the same `students` collection to practice these operations from Java:

- Add a student with an ID, name, course, and score.
- List students in a course who meet a minimum score.
- Update a score by student ID and report whether the student was found.
- Show the student count and average score for each course.

Read the MongoDB connection string from the `MONGODB_URI` environment variable so the same code can connect to a local instance or Atlas.
